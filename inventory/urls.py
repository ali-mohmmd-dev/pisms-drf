# inventory/urls.py  (app-level)
from django.urls import path
from .views import (
    ProductListCreateView,
    ProductDetailView,
    ProductVariantListCreateView,
    VariantDetailView,
    SubVariantListView,
    StockPurchaseView,
    StockSaleView,
    StockLevelView,
    StockReportView,
)

urlpatterns = [
    # ── Products ──────────────────────────────────────────────
    path('products/',          ProductListCreateView.as_view(), name='product-list-create'),
    path('products/<uuid:pk>/', ProductDetailView.as_view(),    name='product-detail'),

    # ── Variants ──────────────────────────────────────────────
    path('products/<uuid:product_id>/variants/',    ProductVariantListCreateView.as_view(), name='product-variants'),
    path('variants/<uuid:pk>/',                     VariantDetailView.as_view(),            name='variant-detail'),

    # ── Sub-Variants ──────────────────────────────────────────
    path('products/<uuid:product_id>/subvariants/', SubVariantListView.as_view(),           name='product-subvariants'),

    # ── Stock ─────────────────────────────────────────────────
    path('stock/',             StockLevelView.as_view(),    name='stock-levels'),
    path('stock/purchase/',    StockPurchaseView.as_view(), name='stock-purchase'),
    path('stock/sale/',        StockSaleView.as_view(),     name='stock-sale'),
    path('stock/report/',      StockReportView.as_view(),   name='stock-report'),
]