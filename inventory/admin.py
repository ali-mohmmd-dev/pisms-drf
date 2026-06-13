from django.contrib import admin
from .models import Products, ProductVariant, VariantOption, SubVariant,StockTransaction

@admin.register(Products)
class ProductsAdmin(admin.ModelAdmin):
    list_display = ['ProductName', 'ProductID', 'ProductCode', 'IsFavourite', 'Active', 'HSNCode', 'TotalStock']
    list_filter = ['IsFavourite', 'Active', 'CreatedDate']
    search_fields = ['ProductName', 'ProductCode', 'HSNCode']
    ordering = ['-CreatedDate']


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ['product', 'name', 'created_at']
    list_filter = ['product', 'created_at']
    search_fields = ['product__ProductName', 'product__ProductCode', 'name']
    ordering = ['-created_at']


@admin.register(VariantOption)
class VariantOptionAdmin(admin.ModelAdmin):
    list_display = ['variant', 'value', 'created_at']
    list_filter = ['variant', 'created_at']
    search_fields = ['variant__product__ProductName', 'variant__product__ProductCode', 'variant__name', 'value']
    ordering = ['-created_at']


@admin.register(SubVariant)
class SubVariantAdmin(admin.ModelAdmin):
    list_display  = ('combination_label', 'product', 'current_stock', 'low_stock_threshold', 'is_low_stock')
    search_fields = ('combination_label', 'product__ProductName')
    list_filter   = ('product',)
    

@admin.register(StockTransaction)
class StockTransactionAdmin(admin.ModelAdmin):
    list_display  = ('sub_variant', 'transaction_type', 'quantity', 'created_at', 'created_by')
    search_fields = ('sub_variant__combination_label',)
    list_filter   = ('transaction_type', 'created_at')