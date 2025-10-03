# store/views.py
from django.contrib import messages
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponseRedirect, HttpResponse
from django.conf import settings
from django.contrib.auth.decorators import login_required  # Importa el decorador
import stripe

from store.forms import ShippingAddressForm
from store.models import ShippingAddress, Coupon
from .models import Product, OrderItem, Order
from orders.forms import AddToCartForm, CheckoutForm
from django.urls import reverse

# Configura tu clave secreta de Stripe


def product_list_view(request):
    products = Product.objects.all()
    # Pasa el recuento del carrito al contexto
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())
    return render(request, 'store/product_list.html', {
        'products': products,
        'cart_count': total_items
    })


def product_detail_view(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = AddToCartForm(initial={'product_id': product.id})
    # Pasa el recuento del carrito al contexto
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())
    return render(request, 'store/product_detail.html', {
        'product': product,
        'form': form,
        'cart_count': total_items
    })


def add_to_cart(request):
    if request.method == 'POST':
        form = AddToCartForm(request.POST)
        if form.is_valid():
            product_id = form.cleaned_data['product_id']
            quantity = form.cleaned_data['quantity']

            cart = request.session.get('cart', {})
            cart[product_id] = cart.get(product_id, 0) + quantity
            request.session['cart'] = cart

            # Devuelve el fragmento de HTML actualizado para HTMX
            total_items = sum(cart.values())
            return render(request, 'orders/partials/cart_count_fragment.html', {'cart_count': total_items})
    return HttpResponseRedirect('/')


@login_required
def cart_view(request):
    # Get the cart from the session. If it doesn't exist, create an empty dictionary.
    cart = request.session.get('cart', {})
    cart_items = []
    subtotal_before_discount = Decimal('0.00')

    # 1. Process the POST request for the coupon form first
    if request.method == 'POST' and 'coupon_code' in request.POST:
        code = request.POST.get('coupon_code', '').strip()
        if code:  # Asegúrate de que el código no esté vacío
            try:
                coupon = Coupon.objects.get(
                    code__iexact=code,
                    active=True,
                    valid_from__lte=timezone.now(),
                    valid_to__gte=timezone.now()
                )
                request.session['coupon_code'] = coupon.code  # <-- Aquí se guarda el cupón en la sesión
                messages.success(request, f'Cupón "{code}" aplicado correctamente.')
            except Coupon.DoesNotExist:
                # Si el cupón no es válido, asegúrate de eliminar cualquier cupón anterior de la sesión
                if 'coupon_code' in request.session:
                    del request.session['coupon_code']
                messages.error(request, 'El cupón introducido no es válido o ha expirado.')
        else:
            # Si se envía un código vacío, también lo quitamos de la sesión
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.info(request, 'Código de cupón vacío. El cupón ha sido retirado.')

        # Siempre redirige después de un POST exitoso para evitar reenvíos de formulario
        return redirect('orders:cart')

    # 2. Calculate the cart subtotal
    # Usamos una copia del carrito para poder modificarlo si un producto no existe
    cart_to_process = dict(cart)

    for product_id_str, quantity in cart_to_process.items():
        try:
            product = get_object_or_404(Product, id=product_id_str)
            price_to_use = product.get_discounted_price()  # Asegúrate de que esto devuelve Decimal

            # Asegúrate de que quantity es un Decimal para cálculos precisos
            item_quantity = Decimal(quantity)

            subtotal = (price_to_use * item_quantity).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

            cart_items.append({
                'product': product,
                'quantity': quantity,  # Mantenemos el original para mostrar
                'subtotal': subtotal
            })
            subtotal_before_discount += subtotal
        except Product.DoesNotExist:
            messages.error(request,
                           f'El producto ID "{product_id_str}" ya no existe y ha sido eliminado de tu carrito.')
            if product_id_str in request.session['cart']:
                del request.session['cart'][product_id_str]
            request.session.modified = True  # Marca la sesión como modificada
            # No redirigimos aquí inmediatamente, continuamos procesando el resto del carrito
            # y mostraremos el mensaje al final.
        except Exception as e:
            messages.error(request,
                           f'Error inesperado con el producto ID "{product_id_str}": {e}. Ha sido eliminado de tu carrito.')
            if product_id_str in request.session['cart']:
                del request.session['cart'][product_id_str]
            request.session.modified = True

    # 3. Apply the discount if a coupon is in the session
    discount = Decimal('0.00')
    total = subtotal_before_discount
    coupon = None
    coupon_code_in_session = request.session.get('coupon_code')

    if coupon_code_in_session:
        try:
            coupon = Coupon.objects.get(
                code__iexact=coupon_code_in_session,
                active=True,
                valid_from__lte=timezone.now(),
                valid_to__gte=timezone.now()
            )

            # Cálculo del descuento con redondeo
            discount_percentage = Decimal(coupon.discount) / Decimal('100')
            discount = (subtotal_before_discount * discount_percentage).quantize(Decimal('0.01'),
                                                                                 rounding=ROUND_HALF_UP)

            total = (subtotal_before_discount - discount).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

            # Asegúrate de que el total nunca sea negativo
            if total < Decimal('0.00'):
                total = Decimal('0.00')

        except Coupon.DoesNotExist:
            # Si el cupón en la sesión ya no es válido, lo eliminamos.
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.error(request, 'El cupón en tu carrito ya no es válido o ha expirado. Ha sido retirado.')
        except Exception as e:
            # Captura cualquier otro error inesperado al procesar el cupón
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.error(request, f'Ocurrió un error al aplicar el cupón guardado: {e}. Ha sido retirado.')

    # 4. Renderiza la plantilla con el contexto final
    return render(request, 'orders/cart.html', {
        'cart_items': cart_items,
        'subtotal_before_discount': subtotal_before_discount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        'discount': discount,
        'total': total,
        'coupon': coupon,
    })


# --- Lógica de Stripe para la vista de checkout ---
@login_required
def checkout(request):
    cart = request.session.get('cart', {})
    if not cart:
        messages.info(request, "Tu carrito está vacío. Por favor, añade productos para continuar.")
        return redirect('orders:cart')

    saved_addresses = ShippingAddress.objects.filter(user=request.user)
    form = ShippingAddressForm()

    # Lógica para procesar la solicitud POST
    if request.method == 'POST':
        selected_address_id = request.POST.get('shipping_address_id')

        # Si se seleccionó una dirección guardada
        if selected_address_id:
            try:
                # Verificar que el ID de la dirección pertenezca al usuario
                address = ShippingAddress.objects.get(id=selected_address_id, user=request.user)
                request.session['shipping_address_id'] = str(address.id)
                messages.success(request, "Dirección de envío seleccionada correctamente.")
                return redirect('orders:process_payment')  # Redirige al proceso de pago
            except ShippingAddress.DoesNotExist:
                messages.error(request, "La dirección seleccionada no es válida. Por favor, inténtalo de nuevo.")

        # Si no se seleccionó ninguna dirección guardada, se procesa la nueva
        else:
            form = ShippingAddressForm(request.POST)
            if form.is_valid():
                address = form.save(commit=False)
                address.user = request.user
                address.save()
                request.session['shipping_address_id'] = str(address.id)
                messages.success(request, "Nueva dirección guardada y seleccionada.")
                return redirect('orders:process_payment')  # Redirige al proceso de pago
            else:
                messages.error(request, "Error al guardar la nueva dirección. Por favor, revisa los datos.")

    # Lógica para la solicitud GET y para manejar errores en POST
    total_price = 0
    cart_items = []
    for product_id, quantity in cart.items():
        product = get_object_or_404(Product, id=product_id)
        subtotal = product.price * Decimal(quantity)
        total_price += subtotal
        cart_items.append({'product': product, 'quantity': quantity, 'subtotal': subtotal})

    # Si no hay una dirección seleccionada en la sesión, se preselecciona la primera si existe
    if 'shipping_address_id' not in request.session and saved_addresses.exists():
        request.session['shipping_address_id'] = str(saved_addresses.first().id)

    context = {
        'cart_items': cart_items,
        'total': total_price,
        'saved_addresses': saved_addresses,
        'form': form,
    }
    return render(request, 'orders/checkout.html', context)

def checkout_complete(request):
    # Esta vista ya no se usará, la reemplazamos con la lógica de Stripe
    # La vista 'success' y la lógica de "webhooks" la reemplazarán
    return redirect('orders:cart')


@login_required
def order_success(request):
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('orders:cart')

    with transaction.atomic():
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

    del request.session['cart']
    return render(request, 'orders/order_success.html', {'order': order})


def order_cancel(request):
    return render(request, 'orders/order_cancel.html')


# --- Funciones nuevas para el panel de usuario ---

@login_required
def dashboard_view(request):
    """
    Muestra el panel principal de la cuenta del usuario y sus direcciones de envío.
    """
    # 1. Obtiene las direcciones de envío del usuario autenticado
    shipping_addresses = ShippingAddress.objects.filter(user=request.user)

    # 2. Crea el contexto para pasar los datos a la plantilla
    context = {
        'shipping_addresses': shipping_addresses,
    }

    # 3. Renderiza la plantilla con el contexto
    return render(request, 'accounts/dashboard.html', context)


@login_required
def order_history_view(request):
    """
    Muestra una tabla con el historial de pedidos del usuario actual.
    Requiere que el usuario esté autenticado.
    """
    # Obtiene todos los pedidos asociados al usuario logueado
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    context = {
        'orders': orders,
    }
    return render(request, 'accounts/order_history.html', context)


@login_required
def order_detail_view(request, order_id):
    """
    Muestra los detalles de un pedido específico para el usuario logueado.
    """
    # Se utiliza el método filter().first() para obtener el pedido si pertenece al usuario.
    # Si no pertenece, retorna None, evitando que un usuario vea los pedidos de otro.
    order = Order.objects.filter(id=order_id, user=request.user).first()

    if not order:
        # Redirige a la lista de pedidos o muestra un error si el pedido no existe o no pertenece al usuario.
        return redirect('orders:order_history')

    # Recupera todos los artículos asociados a esa orden
    order_items = OrderItem.objects.filter(order=order)

    context = {
        'order': order,
        'order_items': order_items
    }
    return render(request, 'accounts/order_detail.html', context)


@login_required
def process_payment(request):
    # Configura la clave secreta desde settings
    stripe.api_key = settings.STRIPE_SECRET_KEY

    # Verificación de conexión con Stripe
    try:
        stripe.Customer.list(limit=1)
        print("✅ Conexión con Stripe exitosa")
    except Exception as e:
        print("❌ Error al conectar con Stripe:", e)
        return HttpResponse(f"Error de conexión con Stripe: {e}", status=500)

    # Verifica que haya una dirección de envío
    shipping_address_id = request.session.get('shipping_address_id')
    if not shipping_address_id:
        return redirect('orders:checkout')

    shipping_address = get_object_or_404(ShippingAddress, id=shipping_address_id, user=request.user)

    # Verifica que el carrito no esté vacío
    cart = request.session.get('cart', {})
    if not cart:
        return redirect('orders:cart')

    # Construye los line_items para Stripe
    line_items = []
    for product_id, quantity in cart.items():
        product = get_object_or_404(Product, id=product_id)
        line_items.append({
            'price_data': {
                'currency': 'usd',
                'product_data': {'name': product.name},
                'unit_amount': int(product.price * 100),
            },
            'quantity': quantity,
        })

    # Crea la sesión de pago
    try:
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=line_items,
            mode='payment',
            customer_email=request.user.email,
            success_url=request.build_absolute_uri('/pedidos/checkout/success/') + '?session_id={CHECKOUT_SESSION_ID}',
            cancel_url=request.build_absolute_uri('/pedidos/checkout/cancel/'),
        )
        return redirect(checkout_session.url, code=303)
    except Exception as e:
        return HttpResponse(f"Hubo un error al procesar el pago: {e}", status=500)


@login_required
def checkout_view(request):
    """
    Maneja el proceso de compra, muestra el resumen del pedido,
    las direcciones de envío y aplica los cupones.
    """
    # 1. Lógica para manejar el carrito y calcular el subtotal
    cart = request.session.get('cart', {})
    cart_items = []
    subtotal_before_discount = Decimal('0.00')

    cart_to_process = dict(cart)

    for product_id_str, quantity in cart_to_process.items():
        try:
            product = get_object_or_404(Product, id=product_id_str)
            price_to_use = product.get_discounted_price()
            item_quantity = Decimal(quantity)
            subtotal = (price_to_use * item_quantity).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

            cart_items.append({
                'product': product,
                'quantity': quantity,
                'subtotal': subtotal
            })
            subtotal_before_discount += subtotal
        except Product.DoesNotExist:
            messages.error(request,
                           f'El producto ID "{product_id_str}" ya no existe y ha sido eliminado de tu carrito.')
            del request.session['cart'][product_id_str]
            request.session.modified = True
        except Exception as e:
            messages.error(request,
                           f'Error inesperado con el producto ID "{product_id_str}": {e}. Ha sido eliminado de tu carrito.')
            del request.session['cart'][product_id_str]
            request.session.modified = True

    if not cart_items:
        messages.info(request, "Tu carrito está vacío. Añade productos antes de proceder al checkout.")
        return redirect('orders:cart')

    # 2. Lógica para aplicar el cupón guardado en la sesión
    discount = Decimal('0.00')
    total = subtotal_before_discount
    coupon = None
    coupon_code_in_session = request.session.get('coupon_code')

    if coupon_code_in_session:
        try:
            coupon = Coupon.objects.get(
                code__iexact=coupon_code_in_session,
                active=True,
                valid_from__lte=timezone.now(),
                valid_to__gte=timezone.now()
            )
            discount_percentage = Decimal(coupon.discount) / Decimal('100')
            discount = (subtotal_before_discount * discount_percentage).quantize(Decimal('0.01'),
                                                                                 rounding=ROUND_HALF_UP)
            total = (subtotal_before_discount - discount).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if total < Decimal('0.00'):
                total = Decimal('0.00')
        except Coupon.DoesNotExist:
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.error(request, 'El cupón en tu carrito ya no es válido o ha expirado. Ha sido retirado.')
        except Exception:
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.error(request, 'Ocurrió un error al aplicar el cupón guardado. Ha sido retirado.')

    # 3. Lógica para procesar el formulario de direcciones de envío
    if request.method == 'POST':
        # Caso 1: Se seleccionó una dirección guardada
        if 'shipping_address_id' in request.POST:
            address_id = request.POST.get('shipping_address_id')
            try:
                request.user.shipping_addresses.get(id=address_id)
                request.session['shipping_address_id'] = address_id

                # *** CORRECCIÓN CLAVE: REDIRIGIR AL SIGUIENTE PASO ***
                return redirect('orders:payment')
            except ShippingAddress.DoesNotExist:
                messages.error(request, "La dirección seleccionada no es válida.")
                # Redirige a la misma página para que el usuario pueda corregir
                return redirect('orders:checkout')

        # Caso 2: Se agregó una nueva dirección
        elif 'add_new_address' in request.POST:
            form = ShippingAddressForm(request.POST)
            if form.is_valid():
                new_address = form.save(commit=False)
                new_address.user = request.user
                new_address.save()
                request.session['shipping_address_id'] = str(new_address.id)

                # *** CORRECCIÓN CLAVE: REDIRIGIR AL SIGUIENTE PASO ***
                return redirect('orders:payment')
            else:
                messages.error(request, "Error al guardar la nueva dirección. Revisa los datos.")
                # El formulario con errores se pasará al contexto para que se muestren

    # 4. Prepara el contexto y renderiza la plantilla para solicitudes GET o POST fallidas
    saved_addresses = request.user.shipping_addresses.all()
    if 'shipping_address_id' not in request.session and saved_addresses:
        # Si no hay dirección en sesión, selecciona la primera por defecto
        request.session['shipping_address_id'] = str(saved_addresses.first().id)

    context = {
        'saved_addresses': saved_addresses,
        'form': form,
        'cart_items': cart_items,
        'subtotal_before_discount': subtotal_before_discount,
        'discount': discount,
        'total': total,
        'coupon': coupon,
    }

    return render(request, 'orders/checkout.html', context)

