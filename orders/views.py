from django.contrib import messages
from django.core.mail import send_mail
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponseRedirect, HttpResponse
from django.conf import settings
from django.contrib.auth.decorators import login_required
import stripe
from django.views.decorators.http import require_POST

from store.forms import ShippingAddressForm
from store.models import ShippingAddress, Coupon
from store.views import get_or_create_stripe_coupon
from .models import Product, OrderItem, Order
from orders.forms import AddToCartForm, CheckoutForm
from django.urls import reverse
from .utils import calculate_cart_totals
import traceback


def product_list_view(request):
    products = Product.objects.all()
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())
    return render(request, 'store/product_list.html', {
        'products': products,
        'cart_count': total_items
    })


def product_detail_view(request, pk):
    # Obtiene el producto. Si no existe, lanza un 404.
    product = get_object_or_404(Product, pk=pk)

    # Obtiene el stock disponible (será 0 si está agotado)
    available_stock = product.stock

    # 1. Inicializa el formulario de carrito
    # La cantidad máxima que el usuario puede solicitar debe ser igual al stock disponible.
    form = AddToCartForm(initial={
        'product_id': product.id
    })

    # 2. Si hay stock disponible, ajustamos el campo de cantidad en el formulario
    # para reflejar el límite de stock. (Asumiendo que AddToCartForm tiene un campo 'quantity').
    if available_stock > 0:
        # Se asume que AddToCartForm tiene un campo 'quantity'
        form.fields['quantity'].widget.attrs['max'] = available_stock
    else:
        # Si no hay stock, el máximo es 0.
        # Esto ayudará a deshabilitar el formulario si se maneja correctamente en la plantilla.
        form.fields['quantity'].widget.attrs['max'] = 0

    # 3. Datos del Carrito
    cart = request.session.get('cart', {})
    total_items = sum(cart.values())

    # 4. Renderiza la plantilla
    return render(request, 'store/product_detail.html', {
        'product': product,
        'form': form,
        'cart_count': total_items,
        # Nota: 'product' ya contiene 'product.stock', que es lo que necesitas en el HTML.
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

            total_items = sum(cart.values())
            return render(request, 'orders/partials/cart_count_fragment.html', {'cart_count': total_items})
    return HttpResponseRedirect('/')


@login_required
def cart_view(request):
    cart = request.session.get('cart', {})
    cart_items = []
    subtotal_before_discount = Decimal('0.00')

    if request.method == 'POST' and 'coupon_code' in request.POST:
        code = request.POST.get('coupon_code', '').strip()
        if code:
            try:
                coupon = Coupon.objects.get(
                    code__iexact=code,
                    active=True,
                    valid_from__lte=timezone.now(),
                    valid_to__gte=timezone.now()
                )
                request.session['coupon_code'] = coupon.code
                messages.success(request, f'Cupón "{code}" aplicado correctamente.')
            except Coupon.DoesNotExist:
                if 'coupon_code' in request.session:
                    del request.session['coupon_code']
                messages.error(request, 'El cupón introducido no es válido o ha expirado.')
        else:
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.info(request, 'Código de cupón vacío. El cupón ha sido retirado.')

        return redirect('orders:cart')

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
            if product_id_str in request.session['cart']:
                del request.session['cart'][product_id_str]
            request.session.modified = True
        except Exception as e:
            messages.error(request,
                           f'Error inesperado con el producto ID "{product_id_str}": {e}. Ha sido eliminado de tu carrito.')
            if product_id_str in request.session['cart']:
                del request.session['cart'][product_id_str]
            request.session.modified = True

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
        except Exception as e:
            if 'coupon_code' in request.session:
                del request.session['coupon_code']
            messages.error(request, f'Ocurrió un error al aplicar el cupón guardado: {e}. Ha sido retirado.')

    return render(request, 'orders/cart.html', {
        'cart_items': cart_items,
        'subtotal_before_discount': subtotal_before_discount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP),
        'discount': discount,
        'total': total,
        'coupon': coupon,
    })


@login_required
def checkout(request):
    cart = request.session.get('cart', {})
    if not cart:
        messages.info(request, "Tu carrito está vacío. Por favor, añade productos para continuar.")
        return redirect('orders:cart')

    saved_addresses = ShippingAddress.objects.filter(user=request.user)
    form = ShippingAddressForm()

    # Lógica para manejar el POST (Selección/Creación de Dirección)
    if request.method == 'POST':
        selected_address_id = request.POST.get('shipping_address_id')

        if selected_address_id:
            try:
                # Asegura que la dirección seleccionada pertenezca al usuario
                address = ShippingAddress.objects.get(id=selected_address_id, user=request.user)
                request.session['shipping_address_id'] = str(address.id)
                messages.success(request, "Dirección de envío seleccionada correctamente.")

                # Redirección correcta al proceso de pago
                return redirect('orders:process_payment')
            except ShippingAddress.DoesNotExist:
                messages.error(request, "La dirección seleccionada no es válida. Por favor, inténtalo de nuevo.")

        elif request.POST.get('add_new_address'):
            form = ShippingAddressForm(request.POST)
            if form.is_valid():
                address = form.save(commit=False)
                address.user = request.user
                address.save()
                request.session['shipping_address_id'] = str(address.id)
                messages.success(request, "Nueva dirección guardada y seleccionada.")

                # Redirección correcta al proceso de pago
                return redirect('orders:process_payment')
            else:
                messages.error(request, "Error al guardar la nueva dirección. Por favor, revisa los datos.")

    # Lógica para mostrar la página (GET)
    totals = calculate_cart_totals(request, cart)

    cart_items_for_template = []
    subtotal_before_discount = Decimal(0.0)

    for product_id, quantity in cart.items():
        product = get_object_or_404(Product, id=product_id)

        price_to_use = product.get_discounted_price()
        subtotal = price_to_use * Decimal(quantity)
        subtotal_before_discount += subtotal

        cart_items_for_template.append({
            'product': product,
            'quantity': quantity,
            'subtotal': subtotal
        })

    if 'shipping_address_id' not in request.session and saved_addresses.exists():
        request.session['shipping_address_id'] = str(saved_addresses.first().id)

    context = {
        'cart_items': cart_items_for_template,
        'subtotal_before_discount': subtotal_before_discount,
        'total': totals['total'],
        'discount': totals['discount'],
        'coupon': totals.get('coupon'),
        'saved_addresses': saved_addresses,
        'form': form,
    }
    return render(request, 'orders/checkout.html', context)


def checkout_complete(request):
    return redirect('orders:cart')


# orders/views.py

@login_required
def order_success(request):
    """
    Función reestructurada para manejar la confirmación de la orden.
    Asume el rol de la vista 'payment_successful' para crear y validar la orden,
    e incluye la reducción de stock.
    """
    # Importaciones necesarias (asegúrate de que estén al inicio de tu views.py)
    # from django.db import transaction
    # from decimal import Decimal
    # import stripe
    # from .models import Product, Order, OrderItem, ShippingAddress
    # from django.contrib import messages

    stripe.api_key = settings.STRIPE_SECRET_KEY
    session_id = request.GET.get('session_id')
    cart = request.session.get('cart', {})

    # === Validaciones y Cálculos ===
    if not cart:
        messages.error(request, "Error: No se encontró el carrito.")
        return redirect('store:product_list')

    # Simplicidad: Asumiendo que la dirección ya está en sesión
    shipping_address_id = request.session.get('shipping_address_id')
    if not shipping_address_id:
        messages.error(request, "Error: No se encontró la dirección de envío.")
        return redirect('orders:checkout')

    try:
        shipping_address_obj = ShippingAddress.objects.get(id=shipping_address_id, user=request.user)
    except ShippingAddress.DoesNotExist:
        messages.error(request, "Error: La dirección de envío no es válida.")
        return redirect('orders:checkout')

    totals = calculate_cart_totals(request, cart)
    final_total = totals.get('total')
    # Asegurarse de que final_total sea Decimal
    if final_total is None:
        messages.error(request, "Error: No se pudo calcular el total del carrito.")
        return redirect('store:product_list')

    coupon_code = request.session.get('coupon_code')
    is_paid_status = False
    order = None

    # === 1. Manejo de Órdenes Pagadas (Stripe) ===
    if session_id:
        try:
            # 1. Evitar duplicados
            if Order.objects.filter(stripe_session_id=session_id).exists():
                order = Order.objects.get(stripe_session_id=session_id)
                # Limpiar la sesión para no causar problemas
                for key in ['cart', 'shipping_address_id', 'coupon_code', 'stripe_session_id', 'stripe_coupon_id']:
                    request.session.pop(key, None)
                messages.info(request, f"El pedido #{order.id} ya había sido procesado.")
                return render(request, 'orders/payment_successful.html', {'order': order})

            # 2. Recuperar y verificar la sesión de Stripe
            session = stripe.checkout.Session.retrieve(session_id)
            if session.payment_status != "paid":
                messages.error(request,
                               f"El pago no fue confirmado como 'pagado'. Estado: {session.payment_status}.")
                return redirect('orders:cart')  # Redirigir al carrito para reintentar

            is_paid_status = True

        except stripe.InvalidRequestError as e:
            messages.error(request, f"Error de Stripe: {e}. Sesión no encontrada.")
            return redirect('orders:checkout')

        except Exception as e:
            messages.error(request, f"Error inesperado: {e}")
            return redirect('orders:checkout')

    else:
        # === 2. Manejo de Órdenes Gratuitas ===
        if final_total > Decimal('0.00'):
            messages.error(request, "Error: Total mayor a cero pero sin sesión de pago.")
            return redirect('orders:checkout')

        is_paid_status = True
        session_id = None

    # === 3. Creación Atómica de la Orden ===
    if not is_paid_status:
        # Esto es un seguro, ya que debería haber sido capturado arriba
        messages.error(request, "No se puede crear la orden sin pago exitoso.")
        return redirect('orders:cart')

    try:
        with transaction.atomic():

            # **1. ACCIÓN CRÍTICA:** Reducir stock DENTRO de la transacción
            # Si reduce_product_stock falla (ej. stock insuficiente), la transacción se revierte.
            reduce_product_stock(cart)

            # 2. Crear la orden principal
            order = Order.objects.create(
                user=request.user,
                total_paid=Decimal(str(final_total)),
                is_paid=is_paid_status,
                status='paid',
                stripe_session_id=session_id,
                coupon_code=coupon_code,
                shipping_address_obj=shipping_address_obj,
                first_name=getattr(shipping_address_obj, 'first_name', request.user.first_name or 'N/A'),
                last_name=getattr(shipping_address_obj, 'last_name', request.user.last_name or 'N/A'),
                customer_email=request.user.email,
                shipping_address=getattr(shipping_address_obj, 'street_address', 'Dirección no especificada'),
                city=getattr(shipping_address_obj, 'city', 'N/A'),
                country=getattr(shipping_address_obj, 'country', 'N/A'),
                zip_code=getattr(shipping_address_obj, 'postal_code', ''),
            )

            # 3. Crear los ítems de la orden
            for product_id, quantity in cart.items():
                product = Product.objects.get(id=product_id)
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    price=product.get_discounted_price(),  # Usar precio con descuento
                    quantity=int(quantity)
                )

            # 4. Enviar el correo de confirmación
            # Llama a tu función de envío de correo aquí si la tienes separada,
            # o incluye el código de envío (usando EmailMultiAlternatives) aquí.
            # send_order_confirmation_email(order) # Ejemplo si tienes una función separada

        # 4. Limpieza final y Éxito
        # Esta sección solo se ejecuta si la transacción atómica fue exitosa
        for key in ['cart', 'shipping_address_id', 'coupon_code', 'stripe_coupon_id', 'stripe_session_id']:
            request.session.pop(key, None)

        messages.success(request, f"¡Tu pedido #{order.id} ha sido procesado con éxito y el stock actualizado!")
        return render(request, 'orders/payment_successful.html', {'order': order})

    except ValueError as e:
        # Captura errores lanzados específicamente por reduce_product_stock (ej. Stock insuficiente)
        messages.error(request, f"No se pudo completar el pedido: {e}")
        return redirect('orders:cart')

    except Exception as e:
        # Captura cualquier otro error (DB, email, etc.)
        messages.error(request, f"Ocurrió un error al finalizar tu pedido: {e}. Contacta a soporte.")
        return redirect('orders:checkout')


def order_cancel(request):
    return render(request, 'orders/order_cancel.html')


@login_required
def dashboard_view(request):
    shipping_addresses = ShippingAddress.objects.filter(user=request.user)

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


@login_required
def order_detail_view(request, order_id):
    order = Order.objects.filter(id=order_id, user=request.user).first()

    if not order:
        return redirect('orders:order_history')

    order_items = OrderItem.objects.filter(order=order)

    context = {
        'order': order,
        'order_items': order_items
    }
    return render(request, 'accounts/order_detail.html', context)


@login_required
def process_payment(request):
    stripe.api_key = settings.STRIPE_SECRET_KEY

    cart_data = request.session.get('cart', {})
    if not cart_data:
        messages.error(request, "Tu carrito está vacío.")
        return redirect('orders:cart')

    # Validación de Stock
    for product_id, quantity in cart_data.items():
        try:
            quantity = int(quantity)
            product = Product.objects.get(id=product_id)

            if product.stock < quantity:
                messages.error(request,
                               f"Lo sentimos, no tenemos suficiente stock para '{product.name}'. "
                               f"Stock disponible: {product.stock} unidades.")
                return redirect('orders:cart')

        except Product.DoesNotExist:
            messages.error(request, "Un producto en tu carrito ya no existe.")
            return redirect('orders:cart')
        except ValueError:
            messages.error(request, "Error en la cantidad de un producto.")
            return redirect('orders:cart')

    totals = calculate_cart_totals(request, cart_data)
    final_total = totals['total']

    # Redirección CRÍTICA para órdenes gratuitas
    if final_total <= Decimal('0.00'):
        # Redirige a payment_successful sin session_id para procesar como orden gratuita.
        return redirect(reverse('orders:payment_successful'))

    try:
        stripe.Customer.list(limit=1)
    except Exception as e:
        print("❌ Error al conectar con Stripe:", e)
        return HttpResponse(f"Error de conexión con Stripe: {e}", status=500)

    shipping_address_id = request.session.get('shipping_address_id')
    if not shipping_address_id:
        messages.error(request, "Por favor, selecciona una dirección de envío.")
        return redirect('orders:checkout')

    try:
        shipping_address = ShippingAddress.objects.get(id=shipping_address_id, user=request.user)
    except ShippingAddress.DoesNotExist:
        messages.error(request, "La dirección de envío seleccionada no es válida.")
        return redirect('orders:checkout')

    line_items = []

    for product_id, quantity in cart_data.items():
        try:
            product = Product.objects.get(id=product_id)
        except Product.DoesNotExist:
            return redirect('orders:cart')

        price_to_use = product.get_discounted_price() or Decimal('0.00')
        # Asegurarse de que el monto sea un entero en centavos
        unit_amount_cents = int((price_to_use * 100).quantize(Decimal('1.'), rounding=ROUND_HALF_UP))

        if unit_amount_cents <= 0:
            print(f"❌ Producto ID {product_id} tiene precio 0 o negativo. Se omite.")
            continue

        line_items.append({
            'price_data': {
                'currency': 'usd',
                'product_data': {'name': product.name},
                'unit_amount': unit_amount_cents,
            },
            'quantity': int(quantity),
        })

    if not line_items:
        return HttpResponse("Error crítico: El carrito está vacío o todos los precios son inválidos.", status=500)

    stripe_coupon_id = request.session.get('stripe_coupon_id')
    discount_parameters = []

    if stripe_coupon_id:
        try:
            stripe.Coupon.retrieve(stripe_coupon_id)
            discount_parameters.append({'coupon': stripe_coupon_id})
        # CORRECCIÓN: Usar stripe.InvalidRequestError
        except stripe.InvalidRequestError as e:
            print(f"⚠️ Cupón Stripe inválido ({stripe_coupon_id}): {e}. Eliminando de la sesión.")
            messages.warning(request, "El cupón de descuento ya no es válido.")
            request.session.pop('stripe_coupon_id', None)
            request.session.pop('coupon_code', None)

    try:
        # Uso de reverse para URLS correctas y robustas
        success_url = request.build_absolute_uri(
            reverse('orders:payment_successful')) + '?session_id={CHECKOUT_SESSION_ID}'
        cancel_url = request.build_absolute_uri(reverse('orders:order_cancel')) # Corregido a order_cancel

        checkout_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=line_items,
            mode='payment',
            customer_email=request.user.email,
            success_url=success_url,
            cancel_url=cancel_url,
            metadata={
                'coupon_code': request.session.get('coupon_code', 'N/A'),
                'stripe_coupon_id': stripe_coupon_id or 'N/A',
                'user_id': request.user.id
            },
            discounts=discount_parameters
        )

        # Guardar el session_id temporalmente para la verificación en payment_successful
        request.session['stripe_session_id'] = checkout_session.id

        return redirect(checkout_session.url, code=303)

    # CORRECCIÓN: Usar stripe.InvalidRequestError
    except stripe.InvalidRequestError as e:
        print(f"❌ ERROR CRÍTICO DE STRIPE (InvalidRequestError): {e}")
        messages.error(request, f"Error al configurar el pago (Stripe error): {e}")
        return redirect('orders:checkout')

    except Exception as e:
        print(f"❌ ERROR GENERAL: {e}")
        messages.error(request, "Hubo un error al crear la sesión de pago. Por favor, inténtelo de nuevo.")
        return redirect('orders:checkout')


@login_required
def checkout_view(request):
    # Vista consolidada en 'checkout'. Redirección de seguridad.
    return redirect('orders:checkout')


@require_POST
def apply_coupon(request):
    code = request.POST.get('code')
    if 'coupon_code' in request.session:
        del request.session['coupon_code']
    if 'stripe_coupon_id' in request.session:
        del request.session['stripe_coupon_id']
    if not code:
        messages.error(request, "El campo del código de cupón no puede estar vacío.")
        return redirect('orders:cart')
    try:
        coupon = Coupon.objects.get(code__iexact=code, active=True)
        if not coupon.is_valid():
            messages.error(request, "Este cupón ya no es válido o ha expirado.")
            return redirect('orders:cart')
        try:
            stripe_coupon_id = get_or_create_stripe_coupon(coupon)
        except Exception as e:
            print(f"Error al sincronizar cupón con Stripe: {e}")
            messages.error(request, "El cupón no se pudo aplicar en este momento. Inténtalo de nuevo.")
            return redirect('orders:cart')
        request.session['coupon_code'] = coupon.code
        request.session['stripe_coupon_id'] = stripe_coupon_id

        messages.success(request, f"Cupón '{coupon.code}' aplicado correctamente. ¡El descuento ya está activo!")

    except Coupon.DoesNotExist:
        messages.error(request, "El código de cupón introducido no es válido.")

    return redirect('orders:cart')


def send_low_stock_alert(product):
    """
    Envía un correo electrónico al administrador notificando que un producto está agotado.
    """
    subject = f"🚨 ALERTA DE STOCK CRÍTICO: Producto Agotado - {product.name}"
    message = (
        f"El producto '{product.name}' (ID: {product.id}) ha llegado a 0 unidades en stock "
        f"tras la última compra. Por favor, reabastece el inventario inmediatamente."
    )

    # ¡IMPORTANTE!: Reemplaza esta lista con las direcciones de correo reales
    recipient_list = ['admin@tudominio.com', 'compras@tudominio.com']

    try:
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,  # Remitente configurado en settings.py
            recipient_list,
            fail_silently=True,  # No queremos que el fallo del correo cancele la orden
        )
        print(f"📧 Alerta de stock enviada para: {product.name}")
    except Exception as e:
        print(f"❌ ERROR al enviar alerta de stock para {product.name}: {e}")


# ----------------------------------------------------------------------
# Función principal actualizada
# ----------------------------------------------------------------------
def reduce_product_stock(cart_data):
    """
    Reduce el stock de los productos y alerta al administrador si el stock llega a cero.
    """

    products_at_zero_stock = []  # Lista para almacenar productos agotados

    try:
        with transaction.atomic():
            for product_id_str, quantity_raw in cart_data.items():

                # Convertir a entero el ID y cantidad
                product_id = int(product_id_str)
                quantity = int(quantity_raw)

                # Bloquea la fila y obtiene el producto
                product = Product.objects.select_for_update().get(id=product_id)

                # 1. Validación de Stock
                if product.stock < quantity:
                    # Lanza error si no hay suficiente stock
                    raise ValueError(
                        f"Stock insuficiente para '{product.name}'. "
                        f"Disponible: {product.stock}, Solicitado: {quantity}."
                    )

                # 2. Actualización de Stock
                product.stock -= quantity
                product.save()  # Guarda la reducción en la DB

                # 3. Verificación de Alerta de Stock Cero (NUEVA LÍNEA)
                if product.stock == 0:
                    products_at_zero_stock.append(product)

            # === Paso Final: Envío de Alertas ===
            # Se ejecuta solo si toda la transacción de DB fue exitosa
            for product in products_at_zero_stock:
                send_low_stock_alert(product)

    # === Manejo de Excepciones ===
    except Product.DoesNotExist:
        error_message = "Error Crítico: Un producto en el carrito ya no existe."
        print(f"[ERROR] {error_message}")
        raise Exception(error_message)

    except ValueError as ve:
        # Stock insuficiente (mensaje amigable al usuario)
        print(f"[ERROR] Validación de stock fallida: {ve}")
        raise

    except Exception as e:
        # Error de base de datos o inesperado
        print(f"[ERROR] Error inesperado en la transacción de stock: {e}")
        raise Exception("Error interno al actualizar el stock. Contacte a soporte.")

@login_required
def payment_successful(request):
    stripe.api_key = settings.STRIPE_SECRET_KEY
    session_id = request.GET.get('session_id')
    cart = request.session.get('cart', {})

    if not cart:
        messages.error(request, "Error: No se encontró el carrito.")
        return redirect('store:product_list')

    # 1. Obtener datos de la sesión/carrito
    shipping_address_id = request.session.get('shipping_address_id')
    if not shipping_address_id:
        messages.error(request, "Error: No se encontró la dirección de envío.")
        return redirect('orders:checkout')

    try:
        shipping_address_obj = ShippingAddress.objects.get(id=shipping_address_id, user=request.user)
    except ShippingAddress.DoesNotExist:
        messages.error(request, "Error: La dirección de envío no es válida.")
        return redirect('orders:checkout')

    totals = calculate_cart_totals(request, cart)
    final_total = totals.get('total')
    if final_total is None:
        messages.error(request, "Error: No se pudo calcular el total del carrito.")
        return redirect('store:product_list')

    coupon_code = request.session.get('coupon_code')
    is_paid_status = False

    # Declaramos 'session' y 'order' fuera de los bloques try/except
    session = None
    order = None

    # 2. Manejo de Órdenes Pagadas (con session_id) o Gratuitas (sin session_id)
    if session_id:
        # 2a. Orden de pago (Stripe)
        try:
            # Si la orden ya fue procesada (evita duplicados)
            if Order.objects.filter(stripe_session_id=session_id).exists():
                order = Order.objects.get(stripe_session_id=session_id)
                messages.info(request, f"El pedido #{order.id} ya había sido procesado.")

                # ... (Limpieza de sesión y redirección omitida para simplificar este flujo) ...
                if request.session.get('stripe_session_id') == session_id:
                    for key in ['cart', 'shipping_address_id', 'coupon_code', 'stripe_session_id', 'stripe_coupon_id']:
                        request.session.pop(key, None)

                return render(request, 'orders/payment_successful.html', {'order': order})

            # Si no existe, recupera la sesión de Stripe
            session = stripe.checkout.Session.retrieve(session_id)

            # === MODIFICACIÓN PARA DEBUGGING: IGNORAR ESTADO DE PAGO (SOLO PARA PRUEBAS) ===
            if session.payment_status != "paid":
                print(
                    f"DEBUG: Pago de Stripe no confirmado. Estado: {session.payment_status}. CONTINUANDO A LA CREACIÓN DE ORDEN PARA DEBUG.")
                messages.warning(request,
                                 f"ADVERTENCIA: Stripe no confirmó el pago (Estado: {session.payment_status}), pero se procederá a la creación de la orden para verificar el flujo.")
                # Aquí es donde estaba el redirect('orders:order_cancel') o redirect('orders:checkout')

            is_paid_status = (session.payment_status == "paid")

        # CORRECCIÓN: Usar stripe.InvalidRequestError
        except stripe.InvalidRequestError as e:
            print(f"Error de Stripe al recuperar la sesión: {e}")
            messages.error(request, "Error de verificación de pago con Stripe. (Sesión no encontrada)")
            return redirect('orders:checkout')

        except Exception as e:
            print(f"Error inesperado al procesar Stripe Session ID: {e}")
            messages.error(request, "Ocurrió un error inesperado al verificar el pago. Intenta nuevamente.")
            return redirect('orders:checkout')

    else:
        # 2b. Orden Gratuita ($0) - Proviene de la redirección de process_payment
        if final_total > Decimal('0.00'):
            # El total es mayor a cero, pero no hay session_id. Error de flujo.
            messages.error(request, "Error: Total mayor a cero pero sin sesión de pago.")
            return redirect('orders:checkout')

        is_paid_status = True
        session_id = None  # Es una orden gratuita

    # Si la orden ya fue creada por el manejo de duplicados, la usamos.
    if order:
        return render(request, 'orders/payment_successful.html', {'order': order})

    # 3. Creación de la orden en la BD
    try:
        with transaction.atomic():
            # Reducir stock *solo una vez*
            reduce_product_stock(cart)

            order = Order.objects.create(
                user=request.user,
                total_paid=Decimal(str(final_total)),
                is_paid=is_paid_status,
                status='paid' if is_paid_status else 'failed',  # Asignar estado basado en is_paid_status
                stripe_session_id=session_id,
                coupon_code=coupon_code,
                shipping_address_obj=shipping_address_obj,
                first_name=getattr(shipping_address_obj, 'first_name', request.user.first_name or 'N/A'),
                last_name=getattr(shipping_address_obj, 'last_name', request.user.last_name or 'N/A'),
                customer_email=request.user.email,
                shipping_address=getattr(shipping_address_obj, 'street_address', 'Dirección no especificada'),
                city=getattr(shipping_address_obj, 'city', 'N/A'),
                country=getattr(shipping_address_obj, 'country', 'N/A'),
                zip_code=getattr(shipping_address_obj, 'postal_code', ''),
            )

            for product_id, quantity in cart.items():
                try:
                    product = Product.objects.get(id=product_id)
                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        price=product.get_discounted_price(),
                        quantity=int(quantity)
                    )
                except Product.DoesNotExist:
                    print(f"Producto con ID {product_id} no encontrado. Saltando.")
                    continue

        # 4. Limpieza de la sesión y respuesta final
        for key in ['cart', 'shipping_address_id', 'coupon_code', 'stripe_coupon_id', 'stripe_session_id']:
            request.session.pop(key, None)

        messages.success(request, f"¡Tu pedido #{order.id} ha sido procesado con éxito!")
        return render(request, 'orders/payment_successful.html', {'order': order})

    except Exception as e:
        traceback.print_exc()
        print(f"❌ ERROR CRÍTICO FINAL EN CREACIÓN DE ORDEN: {e}")
        messages.error(request, "Ocurrió un error al finalizar tu pedido. Intenta nuevamente o contacta a soporte.")
        return redirect('orders:checkout')