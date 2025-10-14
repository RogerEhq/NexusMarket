# store/views.py
from django.contrib import messages
from django.db import transaction
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponseRedirect, HttpResponse
from django.conf import settings
from django.contrib.auth.decorators import login_required
import stripe

from .forms import ReviewForm
from .models import Product, Order, OrderItem, Category, Review, Coupon
from orders.forms import AddToCartForm
from django.db.models import Q, Avg
from .models import Product



# Set your Stripe secret key
stripe.api_key = settings.STRIPE_SECRET_KEY


def product_list_view(request, category_slug=None):
    # Obtiene todas las categorías para mostrarlas en el menú de navegación
    categories = Category.objects.all()

    # Inicialmente, se obtienen todos los productos
    products = Product.objects.all()

    # Si se recibe un 'slug' de categoría en la URL, se filtra
    # 'get_object_or_404' busca el objeto o devuelve un error 404 si no existe
    category = None
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=category)

    # Obtiene el conteo de ítems en el carrito de la sesión
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())

    # Renderiza la plantilla con los datos del contexto
    return render(request, 'store/product_list.html', {
        'products': products,
        'categories': categories,  # Pasa las categorías al contexto
        'category': category,  # Pasa la categoría actual (si se filtró)
        'cart_count': total_items
    })


def product_detail_view(request, pk):
    product = get_object_or_404(Product, pk=pk)

    # --- INICIO: LÓGICA DE CONTROL DE STOCK (NUEVO) ---
    available_stock = product.stock

    # Prepara el formulario AddToCart con el producto ID
    form = AddToCartForm(initial={'product_id': product.id})

    # Ajusta el stock máximo permitido en el formulario
    if available_stock > 0:
        # Si hay stock, se establece el máximo de compra al stock disponible
        form.fields['quantity'].widget.attrs['max'] = available_stock
    else:
        # Si el stock es 0, el máximo es 0, lo que ayuda a deshabilitar el campo en HTML
        form.fields['quantity'].widget.attrs['max'] = 0

    # --- FIN: LÓGICA DE CONTROL DE STOCK ---

    # 1. LÓGICA EXISTENTE DEL CARRITO
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())

    # 2. LÓGICA DE COMENTARIOS
    reviews = Review.objects.filter(product=product, is_approved=True)
    average_rating = reviews.aggregate(Avg('rating'))['rating__avg']

    user_review = None
    review_form = None

    if request.user.is_authenticated:
        # Intentar obtener la reseña del usuario actual
        try:
            user_review = Review.objects.get(product=product, user=request.user)
        except Review.DoesNotExist:
            pass

        # === Manejo del POST de Reseña ===
        if request.method == 'POST' and 'review_submit' in request.POST:
            review_form = ReviewForm(request.POST, instance=user_review)
            if review_form.is_valid():
                review = review_form.save(commit=False)
                review.product = product
                review.user = request.user
                review.save()
                messages.success(request, "Tu reseña ha sido guardada/actualizada. Se mostrará una vez aprobada.")
                # Usa 'product.pk' para mantener la consistencia
                return redirect('store:product_detail', pk=product.pk)
            else:
                messages.error(request, "Error al enviar la reseña. Revisa los campos.")
        else:
            # Inicializar el formulario para GET
            review_form = ReviewForm(instance=user_review)
    else:
        # Si el usuario no está autenticado
        review_form = ReviewForm()

    context = {
        'product': product,
        'form': form,  # Formulario AddToCart (ACTUALIZADO con stock)
        'cart_count': total_items,

        # Datos para Comentarios/Reseñas
        'reviews': reviews,
        'review_form': review_form,
        'user_review': user_review,
        'average_rating': average_rating,

        # Añadir stock disponible al contexto si se necesita como variable separada (Opcional)
        'available_stock': available_stock,
    }
    return render(request, 'store/product_detail.html', context)


def add_to_cart(request):
    if request.method == 'POST':
        form = AddToCartForm(request.POST)
        if form.is_valid():
            product_id = str(form.cleaned_data['product_id'])  # Asegura que la clave sea string
            quantity = form.cleaned_data.get('quantity', 1)    # Valor por defecto si no se envía

            cart = request.session.get('cart', {})
            cart[product_id] = cart.get(product_id, 0) + quantity
            request.session['cart'] = cart

            total_items = sum(cart.values())

            if request.headers.get('HX-Request'):  # Detecta si es una petición HTMX
                return render(request, 'orders/partials/cart_count_fragment.html', {
                    'cart_count': total_items
                })

            return HttpResponseRedirect('/')  # Redirección normal si no es HTMX

    return HttpResponseRedirect('/')


# This view is for handling the Stripe checkout process.
def checkout(request):
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('orders:cart')

    line_items = []
    total_price = 0

    for product_id, quantity in cart.items():
        product = get_object_or_404(Product, id=product_id)
        total_price += product.price * quantity

        line_items.append({
            'price_data': {
                'currency': 'usd',
                'product_data': {
                    'name': product.name,
                },
                'unit_amount': int(product.price * 100),
            },
            'quantity': quantity,
        })

    try:
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=line_items,
            mode='payment',
            success_url=request.build_absolute_uri('success/') + '?session_id={CHECKOUT_SESSION_ID}',
            cancel_url=request.build_absolute_uri('cancel/'),
        )
        return redirect(checkout_session.url, code=303)
    except Exception as e:
        return HttpResponse(f"Hubo un error al procesar el pago: {e}", status=500)


@login_required
def order_success(request):
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('orders:cart')

    with transaction.atomic():
        # Create the order and associate it with the logged-in user
        order = Order.objects.create(
            user=request.user,
            customer_email=request.user.email,
            total_paid=0
        )
        total_paid = 0
        for product_id, quantity in cart.items():
            product = get_object_or_404(Product, id=product_id)
            OrderItem.objects.create(
                order=order,
                product=product,
                price=product.price,
                quantity=quantity
            )
            total_paid += product.price * quantity

        order.total_paid = total_paid
        order.save()

    # Clear the session cart
    del request.session['cart']
    return render(request, 'orders/order_success.html', {'order': order})


def order_cancel(request):
    return render(request, 'orders/order_cancel.html')


@login_required
def dashboard_view(request):
    shipping_addresses = request.user.shipping_addresses.all()
    print(f"Direcciones de envío encontradas para {request.user.username}: {shipping_addresses}")

    context = {
        'shipping_addresses': shipping_addresses,
    }

    return render(request, 'accounts/dashboard.html', context)


@login_required
def order_history_view(request):
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    context = {
        'orders': orders,
    }
    return render(request, 'accounts/order_history.html', context)


# The 'cart_context' and 'cart_count_fragment' functions are not
# strictly necessary if 'add_to_cart' handles the HTMX fragment.
# If you decide to keep them, they should be placed in the appropriate location.
def cart_context(request):
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())
    return {'cart_count': total_items}


def cart_count_fragment(request):
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())
    return render(request, 'store/partials/cart_count_fragment.html', {'cart_count': total_items})

def search_results(request):
    query = request.GET.get('q')
    if query:
        # Busca productos cuyo nombre o descripción contengan la palabra clave.
        products = Product.objects.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        ).distinct()
    else:
        # Si la consulta está vacía, devuelve todos los productos o una lista vacía.
        products = Product.objects.all()

    context = {
        'query': query,
        'products': products
    }
    return render(request, 'store/search_results.html', context)


stripe.api_key = settings.STRIPE_SECRET_KEY


def get_or_create_stripe_coupon(coupon_obj: Coupon):
    """
    Busca el ID de cupón de Stripe guardado en la BD. Si no existe o es inválido,
    lo crea o lo sincroniza con Stripe. Devuelve el ID de Stripe válido.
    """

    # Intentar usar el ID de Stripe ya guardado en la BD
    if coupon_obj.stripe_coupon_id:
        try:
            # 🔑 VERIFICACIÓN: Intentar recuperar para asegurar que no ha sido borrado en Stripe
            stripe.Coupon.retrieve(coupon_obj.stripe_coupon_id)
            return coupon_obj.stripe_coupon_id

        # 🔑 CORRECCIÓN: Usar stripe.InvalidRequestError directamente
        except stripe.InvalidRequestError:
            # Si el ID ya no existe en Stripe (fue borrado), limpiamos el campo para recrearlo.
            coupon_obj.stripe_coupon_id = None
            coupon_obj.save()

    # 🔑 Si no tiene ID o se acaba de limpiar, lo creamos
    try:
        external_id = f"django_{coupon_obj.code.upper()}_{coupon_obj.discount}"

        stripe_coupon = stripe.Coupon.create(
            percent_off=coupon_obj.discount,  # Usamos el porcentaje
            duration='once',
            id=external_id,  # Usar ID externo único
            name=f"Descuento {coupon_obj.discount}%"
        )

        # 🔑 GUARDAR el ID generado por Stripe (Ej: promo_...)
        coupon_obj.stripe_coupon_id = stripe_coupon.id
        coupon_obj.save()

        return stripe_coupon.id  # Devolvemos el ID de Stripe

    # 🔑 CORRECCIÓN: Usar stripe.StripeError directamente
    except stripe.StripeError as e:
        if 'Coupon already exists' in str(e):

            # Si ya existe, intentamos recuperarlo por el ID externo y guardamos su ID oficial
            try:
                existing_coupon = stripe.Coupon.retrieve(external_id)
                coupon_obj.stripe_coupon_id = existing_coupon.id
                coupon_obj.save()
                return existing_coupon.id
            except stripe.InvalidRequestError as e_retrieve:
                # Si falla al recuperarlo, imprimimos y devolvemos None
                print(f"ERROR AL RECUPERAR CUPÓN EXISTENTE {external_id}: {e_retrieve}")
                return None

        print(f"ERROR FATAL AL CREAR CUPÓN EN STRIPE: {e}")
        return None  # Devolver None en caso de error