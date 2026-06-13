import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.db.models import F
from versatileimagefield.fields import VersatileImageField


# ─────────────────────────────────────────────
# 1. PRODUCTS  
# ─────────────────────────────────────────────
class Products(models.Model):
    id            = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ProductID     = models.BigIntegerField(unique=True)
    ProductCode   = models.CharField(max_length=255, unique=True)
    ProductName   = models.CharField(max_length=255)
    ProductImage  = VersatileImageField(upload_to='uploads/', blank=True, null=True)
    CreatedDate   = models.DateTimeField(auto_now_add=True)
    UpdatedDate   = models.DateTimeField(blank=True, null=True)
    CreatedUser   = models.ForeignKey(
                        'auth.User',
                        related_name='user%(class)s_objects',
                        on_delete=models.CASCADE,
                    )
    IsFavourite   = models.BooleanField(default=False)
    Active        = models.BooleanField(default=True)
    HSNCode       = models.CharField(max_length=255, blank=True, null=True)
    TotalStock    = models.DecimalField(
                        default=0.00, max_digits=20,
                        decimal_places=8, blank=True, null=True
                    )

    class Meta:
        db_table        = 'products_product'
        verbose_name    = _('product')
        verbose_name_plural = _('products')
        unique_together = (('ProductCode', 'ProductID'),)
        ordering        = ('-CreatedDate', 'ProductID')

    def __str__(self):
        return f"{self.ProductName} ({self.ProductCode})"


# ─────────────────────────────────────────────
# 2. PRODUCT VARIANT  (e.g. "Size", "Color")
# ─────────────────────────────────────────────
class ProductVariant(models.Model):
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product     = models.ForeignKey(
                      Products,
                      on_delete=models.CASCADE,
                      related_name='variants',
                  )
    name        = models.CharField(max_length=100)          # e.g. "Size", "Color"
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table        = 'product_variant'
        # A product cannot have two variants with the same name (e.g. two "Size" variants)
        unique_together = (('product', 'name'),)
        ordering        = ('created_at',)
        indexes         = [
            models.Index(fields=['product'], name='idx_variant_product'),
        ]

    def __str__(self):
        return f"{self.product.ProductName} — {self.name}"


# ─────────────────────────────────────────────
# 3. VARIANT OPTION  (e.g. "S", "M", "Red")
# ─────────────────────────────────────────────
class VariantOption(models.Model):
    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    variant     = models.ForeignKey(
                      ProductVariant,
                      on_delete=models.CASCADE,
                      related_name='options',
                  )
    value       = models.CharField(max_length=100)          # e.g. "S", "Red"
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table        = 'variant_option'
        # A variant cannot have duplicate option values (e.g. two "S" in Size)
        unique_together = (('variant', 'value'),)
        ordering        = ('created_at',)
        indexes         = [
            models.Index(fields=['variant'], name='idx_option_variant'),
        ]

    def __str__(self):
        return f"{self.variant.name}: {self.value}"


# ─────────────────────────────────────────────
# 4. SUB-VARIANT  (auto-generated combinations)
#    e.g. Shirt / S / Red,  Shirt / M / Blue
# ─────────────────────────────────────────────
class SubVariant(models.Model):
    id                  = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product             = models.ForeignKey(
                              Products,
                              on_delete=models.CASCADE,
                              related_name='sub_variants',
                          )
    # M2M to VariantOption — the combination of options that defines this sub-variant
    options             = models.ManyToManyField(
                              VariantOption,
                              related_name='sub_variants',
                          )
    # Human-readable label built at creation time, e.g. "S / Red"
    combination_label   = models.CharField(max_length=500)
    current_stock       = models.DecimalField(
                              default=0.00, max_digits=20,
                              decimal_places=8,
                          )
    # Bonus 6.4 — low stock alert threshold
    low_stock_threshold = models.DecimalField(
                              default=0.00, max_digits=20,
                              decimal_places=8,
                          )
    created_at          = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sub_variant'
        ordering = ('combination_label',)
        indexes  = [
            models.Index(fields=['product'], name='idx_subvariant_product'),
        ]
        # Note: uniqueness of option combinations is enforced at the
        # application level inside the serializer/service layer because
        # Django does not support unique constraints on M2M fields at DB level.
        # We store combination_label and enforce unique_together on it:
        unique_together = (('product', 'combination_label'),)

    def __str__(self):
        return f"{self.product.ProductName} / {self.combination_label}"

    @property
    def is_low_stock(self):
        """Returns True when stock is at or below the alert threshold."""
        return self.current_stock <= self.low_stock_threshold


# ─────────────────────────────────────────────
# 5. STOCK TRANSACTION
# ─────────────────────────────────────────────
class StockTransaction(models.Model):

    class TransactionType(models.TextChoices):
        PURCHASE = 'PURCHASE', _('Purchase')
        SALE     = 'SALE',     _('Sale')

    id               = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sub_variant      = models.ForeignKey(
                           SubVariant,
                           on_delete=models.CASCADE,
                           related_name='transactions',
                       )
    transaction_type = models.CharField(
                           max_length=10,
                           choices=TransactionType.choices,
                       )
    quantity         = models.DecimalField(max_digits=20, decimal_places=8)
    notes            = models.TextField(blank=True, null=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    created_by       = models.ForeignKey(
                           'auth.User',
                           on_delete=models.SET_NULL,
                           null=True, blank=True,
                           related_name='stock_transactions',
                       )

    class Meta:
        db_table = 'stock_transaction'
        ordering = ('-created_at',)
        indexes  = [
            models.Index(fields=['sub_variant'],      name='idx_tx_subvariant'),
            models.Index(fields=['transaction_type'], name='idx_tx_type'),
            models.Index(fields=['created_at'],       name='idx_tx_created_at'),
        ]

    def __str__(self):
        return f"{self.transaction_type} | {self.sub_variant} | qty={self.quantity}"

    def save(self, *args, **kwargs):
        """
        Override save() to:
          1. Guard against negative stock on SALE.
          2. Update SubVariant.current_stock atomically using F().
          3. Keep Products.TotalStock in sync.
        Always wrap callers in transaction.atomic().
        """
        from django.db import transaction

        with transaction.atomic():
            # Lock the sub_variant row to prevent race conditions
            sv = SubVariant.objects.select_for_update().get(pk=self.sub_variant_id)

            if self.transaction_type == self.TransactionType.SALE:
                if sv.current_stock < self.quantity:
                    raise ValueError(
                        f"Insufficient stock. Available: {sv.current_stock}, "
                        f"Requested: {self.quantity}"
                    )
                delta = -self.quantity
            else:
                delta = self.quantity

            super().save(*args, **kwargs)

            # Update sub-variant stock
            SubVariant.objects.filter(pk=sv.pk).update(
                current_stock=F('current_stock') + delta
            )

            # Keep TotalStock on Products in sync
            Products.objects.filter(pk=sv.product_id).update(
                TotalStock=F('TotalStock') + delta
            )