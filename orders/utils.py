# orders/utils.py

import stripe
from django.db import transaction
from django.utils import timezone
from store.models import Product, Coupon # Asegúrate de que Coupon esté definido
from decimal import Decimal

# --- FUNCIONES DE UTILIDAD ---

def calculate_cart_totals(request, cart):
    """
    Calcula el subtotal del carrito, aplica el descuento del cupón (si es válido)
    y devuelve el total final a pagar.
    """
    # Usamos Decimal para manejar dinero con precisión
    subtotal = Decimal('0.00')
    discount_amount = Decimal('0.00')

    # 1. Calcular el subtotal de todos los artículos (aplicando solo ofertas de producto)
    for product_id, quantity in cart.items():
        try:
            product = Product.objects.get(id=product_id)
            # Asegúrate de que product.get_discounted_price() devuelve un Decimal o float que se convierte
            price_to_use = Decimal(str(product.get_discounted_price()))
            subtotal += price_to_use * Decimal(quantity)
        except Product.DoesNotExist:
            continue
        except Exception:
            # Captura errores de conversión si product.get_discounted_price() no es confiable
            continue

    # 2. Aplicar descuento del cupón (si existe y es válido)
    coupon_code = request.session.get('coupon_code')
    if coupon_code:
        try:
            coupon = Coupon.objects.get(
                code=coupon_code,
                active=True,
                valid_from__lte=timezone.now(),
                valid_to__gte=timezone.now()
            )

            # Aplicar el descuento sobre el subtotal
            discount_percentage = coupon.discount / 100
            discount_amount = subtotal * Decimal(discount_percentage)

        except Coupon.DoesNotExist:
            # No hacemos nada, el cupón simplemente no se aplica
            pass

    # 3. Calcular el total final
    final_total = subtotal - discount_amount

    # Asegura que el total nunca sea negativo
    if final_total < 0:
        final_total = Decimal('0.00')

    return {
        'subtotal_before_discount': float(subtotal),
        'discount': float(discount_amount),
        'total': float(final_total)
    }


def reduce_product_stock(cart_data):
    """
    Recorre el carrito y reduce el stock de cada producto.
    Utiliza transacciones y select_for_update para prevenir condiciones de carrera.
    """

    # Esta función ahora no necesita el decorador @transaction.atomic()
    # porque siempre se llama DENTRO de un bloque transaction.atomic() en views.py.
    for product_id, quantity in cart_data.items():
        try:
            quantity = int(quantity)

            # Bloquea la fila del producto para esta transacción
            product = Product.objects.select_for_update().get(id=product_id)

            if product.stock < quantity:
                # Lanza un error si hay stock insuficiente (esto revertirá la transacción)
                raise ValueError(f"Stock insuficiente para {product.name} durante la deducción post-pago.")

            product.stock -= quantity
            product.save()

        except Product.DoesNotExist:
            # Si el producto fue eliminado, revertimos
            raise Product.DoesNotExist(f"Producto ID {product_id} no encontrado en la base de datos.")
        except Exception as e:
            # Cualquier otro error revierte la operación
            raise e