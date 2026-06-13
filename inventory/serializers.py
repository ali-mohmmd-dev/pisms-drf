# inventory/serializers.py
import uuid
from itertools import product as cartesian_product
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from .models import Products, ProductVariant, VariantOption, SubVariant, StockTransaction
from django.contrib.auth.models import User



# ─────────────────────────────────────────────
# VARIANT OPTION
# ─────────────────────────────────────────────
class VariantOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model  = VariantOption
        fields = ('id', 'value')


# ─────────────────────────────────────────────
# PRODUCT VARIANT
# ─────────────────────────────────────────────
class ProductVariantSerializer(serializers.ModelSerializer):
    options = VariantOptionSerializer(many=True, read_only=True)

    class Meta:
        model  = ProductVariant
        fields = ('id', 'name', 'options')


# ─────────────────────────────────────────────
# SUB VARIANT
# ─────────────────────────────────────────────
class SubVariantSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='combination_label')
    stock = serializers.DecimalField(source='current_stock', max_digits=20, decimal_places=8)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model  = SubVariant
        fields = ('id', 'name', 'stock', 'low_stock_threshold', 'is_low_stock')


# ─────────────────────────────────────────────
# PRODUCT LIST  (lightweight — for list page)
# ─────────────────────────────────────────────
class ProductListSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='ProductName')
    product_code = serializers.CharField(source='ProductCode')
    hsn_code = serializers.CharField(source='HSNCode', required=False, allow_blank=True, allow_null=True)
    total_stock = serializers.DecimalField(source='TotalStock', max_digits=20, decimal_places=8, read_only=True)
    is_active = serializers.BooleanField(source='Active', default=True)
    is_favourite = serializers.BooleanField(source='IsFavourite', default=False)
    created_at = serializers.DateTimeField(source='CreatedDate', read_only=True)
    image = serializers.ImageField(source='ProductImage', required=False, allow_null=True)

    class Meta:
        model = Products
        fields = (
            'id', 'name', 'product_code', 'hsn_code', 'total_stock',
            'is_active', 'is_favourite', 'created_at', 'image',
        )


# ─────────────────────────────────────────────
# PRODUCT DETAIL  (full — includes variants & sub-variants)
# ─────────────────────────────────────────────
class ProductDetailSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='ProductName')
    product_code = serializers.CharField(source='ProductCode')
    hsn_code = serializers.CharField(source='HSNCode', required=False, allow_blank=True, allow_null=True)
    total_stock = serializers.DecimalField(source='TotalStock', max_digits=20, decimal_places=8, read_only=True)
    is_active = serializers.BooleanField(source='Active', default=True)
    is_favourite = serializers.BooleanField(source='IsFavourite', default=False)
    created_at = serializers.DateTimeField(source='CreatedDate', read_only=True)
    updated_at = serializers.DateTimeField(source='UpdatedDate', read_only=True)
    image = serializers.ImageField(source='ProductImage', required=False, allow_null=True)
    variants    = ProductVariantSerializer(many=True, read_only=True)
    sub_variants = SubVariantSerializer(many=True, read_only=True)

    class Meta:
        model  = Products
        fields = (
            'id', 'name', 'product_code', 'hsn_code', 'total_stock',
            'is_active', 'is_favourite', 'created_at', 'updated_at', 'image',
            'variants', 'sub_variants',
        )


# ─────────────────────────────────────────────
# PRODUCT CREATE  (handles nested variants + auto sub-variant generation)
# ─────────────────────────────────────────────
class VariantInputSerializer(serializers.Serializer):
    """Used only for input validation inside ProductCreateSerializer."""
    name    = serializers.CharField(max_length=100)
    options = serializers.ListField(
        child=serializers.CharField(max_length=100),
        min_length=1,
    )

    def to_internal_value(self, data):
        if isinstance(data, dict) and 'options' in data and isinstance(data['options'], str):
            data = data.copy()
            data['options'] = [opt.strip() for opt in data['options'].split(',') if opt.strip()]
        return super().to_internal_value(data)


class ProductCreateSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='ProductName')
    product_code = serializers.CharField(source='ProductCode')
    hsn_code = serializers.CharField(source='HSNCode', required=False, allow_blank=True, allow_null=True)
    image = serializers.ImageField(source='ProductImage', required=False, allow_null=True)
    is_favourite = serializers.BooleanField(source='IsFavourite', default=False)
    variants = VariantInputSerializer(many=True, write_only=True)

    class Meta:
        model  = Products
        fields = (
            'name', 'product_code', 'hsn_code', 'image',
            'is_favourite', 'variants',
        )

    def to_internal_value(self, data):
        # Since 'variants' might be passed as a JSON-stringified array in multipart/form-data
        if isinstance(data, dict) and 'variants' in data and isinstance(data['variants'], str):
            import json
            try:
                mutable_data = data.copy()
                mutable_data['variants'] = json.loads(data['variants'])
                data = mutable_data
            except Exception:
                pass
        return super().to_internal_value(data)

    # ── Validation ───────────────────────────
    def validate_variants(self, variants):
        # At least one variant required
        if not variants:
            raise serializers.ValidationError("At least one variant is required.")

        # No duplicate variant names (e.g. two "Size" variants)
        names = [v['name'].lower() for v in variants]
        if len(names) != len(set(names)):
            raise serializers.ValidationError("Duplicate variant names are not allowed.")

        return variants

    # ── Create ───────────────────────────────
    def create(self, validated_data):
        variants_data = validated_data.pop('variants')
        request       = self.context.get('request')

        with transaction.atomic():
            # Auto-generate ProductID from max existing + 1
            last = Products.objects.order_by('-ProductID').first()
            product_id = (last.ProductID + 1) if last else 1

            user = request.user if (request and request.user and request.user.is_authenticated) else User.objects.first()

            # Create the product
            product = Products.objects.create(
                **validated_data,
                ProductID   = product_id,
                CreatedUser = user,
                TotalStock  = 0,
            )

            # Create variants + options, collect option id lists
            all_option_id_lists = []

            for variant_data in variants_data:
                variant = ProductVariant.objects.create(
                    product = product,
                    name    = variant_data['name'],
                )
                option_ids = []
                for opt_value in variant_data['options']:
                    opt = VariantOption.objects.create(
                        variant = variant,
                        value   = opt_value.strip(),
                    )
                    option_ids.append(opt.id)
                all_option_id_lists.append(option_ids)

            # Generate sub-variants (Cartesian product)
            self._generate_sub_variants(product, all_option_id_lists)

        return product

    def _generate_sub_variants(self, product, all_option_id_lists):
        """
        Takes a list of lists of VariantOption IDs and creates
        one SubVariant row per combination.

        Example:
            all_option_id_lists = [
                [uuid_S, uuid_M, uuid_L],    ← Size options
                [uuid_Red, uuid_Blue],        ← Color options
            ]
            Generates 3×2 = 6 SubVariant rows.
        """
        # Fetch all options once to build labels efficiently
        all_ids    = [oid for sublist in all_option_id_lists for oid in sublist]
        option_map = {
            opt.id: opt.value
            for opt in VariantOption.objects.filter(id__in=all_ids)
        }

        for combo in cartesian_product(*all_option_id_lists):
            label = " / ".join(option_map[oid] for oid in combo)

            # Skip if this combination already exists (safety check)
            if SubVariant.objects.filter(product=product, combination_label=label).exists():
                continue

            sv = SubVariant.objects.create(
                product           = product,
                combination_label = label,
                current_stock     = 0,
            )
            sv.options.set(combo)   # M2M — link the VariantOption rows


# ─────────────────────────────────────────────
# PRODUCT UPDATE
# ─────────────────────────────────────────────
class ProductUpdateSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='ProductName', required=False)
    product_code = serializers.CharField(source='ProductCode', required=False)
    hsn_code = serializers.CharField(source='HSNCode', required=False, allow_blank=True, allow_null=True)
    is_active = serializers.BooleanField(source='Active', required=False)
    is_favourite = serializers.BooleanField(source='IsFavourite', required=False)
    image = serializers.ImageField(source='ProductImage', required=False, allow_null=True)

    class Meta:
        model  = Products
        fields = ('name', 'product_code', 'hsn_code', 'is_active', 'is_favourite', 'image')

    def update(self, instance, validated_data):
        instance.UpdatedDate = timezone.now()
        return super().update(instance, validated_data)


# ─────────────────────────────────────────────
# ADD VARIANT TO EXISTING PRODUCT
# ─────────────────────────────────────────────
class AddVariantSerializer(serializers.Serializer):
    name    = serializers.CharField(max_length=100)
    options = serializers.ListField(
        child=serializers.CharField(max_length=100),
        min_length=1,
    )

    def validate_name(self, value):
        product = self.context['product']
        if ProductVariant.objects.filter(product=product, name__iexact=value).exists():
            raise serializers.ValidationError(
                f"Variant '{value}' already exists for this product."
            )
        return value

    def save(self):
        product = self.context['product']

        with transaction.atomic():
            variant = ProductVariant.objects.create(
                product = product,
                name    = self.validated_data['name'],
            )
            new_option_ids = []
            for val in self.validated_data['options']:
                opt = VariantOption.objects.create(variant=variant, value=val.strip())
                new_option_ids.append(opt.id)

            # Regenerate sub-variants — combine new options with all existing ones
            existing_variants = product.variants.exclude(pk=variant.pk).prefetch_related('options')
            existing_option_id_lists = [
                list(v.options.values_list('id', flat=True))
                for v in existing_variants
            ]

            all_option_id_lists = existing_option_id_lists + [new_option_ids]

            # Delete old sub-variants and regenerate all
            product.sub_variants.all().delete()
            Products.objects.filter(pk=product.pk).update(TotalStock=0)

            # Re-use the same generation logic
            creator = ProductCreateSerializer()
            creator._generate_sub_variants(product, all_option_id_lists)

        return variant


# ─────────────────────────────────────────────
# STOCK TRANSACTION — PURCHASE
# ─────────────────────────────────────────────
class StockPurchaseSerializer(serializers.Serializer):
    sub_variant_id = serializers.UUIDField()
    quantity       = serializers.DecimalField(max_digits=20, decimal_places=8, min_value=0.00000001)
    notes          = serializers.CharField(required=False, allow_blank=True)

    def validate_sub_variant_id(self, value):
        try:
            self.context['sub_variant'] = SubVariant.objects.get(pk=value)
        except SubVariant.DoesNotExist:
            raise serializers.ValidationError("Sub-variant not found.")
        return value

    def save(self):
        request     = self.context.get('request')
        sub_variant = self.context['sub_variant']

        tx = StockTransaction.objects.create(
            sub_variant      = sub_variant,
            transaction_type = StockTransaction.TransactionType.PURCHASE,
            quantity         = self.validated_data['quantity'],
            notes            = self.validated_data.get('notes', ''),
            created_by       = request.user if request else None,
        )
        return tx


# ─────────────────────────────────────────────
# STOCK TRANSACTION — SALE
# ─────────────────────────────────────────────
class StockSaleSerializer(serializers.Serializer):
    sub_variant_id = serializers.UUIDField()
    quantity       = serializers.DecimalField(max_digits=20, decimal_places=8, min_value=0.00000001)
    notes          = serializers.CharField(required=False, allow_blank=True)

    def validate_sub_variant_id(self, value):
        try:
            self.context['sub_variant'] = SubVariant.objects.get(pk=value)
        except SubVariant.DoesNotExist:
            raise serializers.ValidationError("Sub-variant not found.")
        return value

    def validate(self, data):
        # Cross-field check — quantity must not exceed available stock
        sub_variant = self.context.get('sub_variant')
        if sub_variant and data['quantity'] > sub_variant.current_stock:
            raise serializers.ValidationError({
                'quantity': (
                    f"Insufficient stock. "
                    f"Available: {sub_variant.current_stock}, "
                    f"Requested: {data['quantity']}"
                )
            })
        return data

    def save(self):
        request     = self.context.get('request')
        sub_variant = self.context['sub_variant']

        tx = StockTransaction.objects.create(
            sub_variant      = sub_variant,
            transaction_type = StockTransaction.TransactionType.SALE,
            quantity         = self.validated_data['quantity'],
            notes            = self.validated_data.get('notes', ''),
            created_by       = request.user if request else None,
        )
        return tx


# ─────────────────────────────────────────────
# STOCK TRANSACTION — READ (for report & levels)
# ─────────────────────────────────────────────
class StockTransactionSerializer(serializers.ModelSerializer):
    sub_variant     = SubVariantSerializer(read_only=True)
    product_name    = serializers.CharField(source='sub_variant.product.ProductName', read_only=True)
    product_code    = serializers.CharField(source='sub_variant.product.ProductCode', read_only=True)
    transaction_type = serializers.SerializerMethodField()

    class Meta:
        model  = StockTransaction
        fields = (
            'id', 'product_name', 'product_code',
            'sub_variant', 'transaction_type',
            'quantity', 'notes', 'created_at', 'created_by',
        )

    def get_transaction_type(self, obj):
        return obj.transaction_type.lower()