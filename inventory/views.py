# inventory/views.py
import logging
from django.db.models import Q
from rest_framework import status, generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend

from .models import Products, ProductVariant, SubVariant, StockTransaction
from .serializers import (
    ProductListSerializer,
    ProductDetailSerializer,
    ProductCreateSerializer,
    ProductUpdateSerializer,
    ProductVariantSerializer,
    SubVariantSerializer,
    AddVariantSerializer,
    StockPurchaseSerializer,
    StockSaleSerializer,
    StockTransactionSerializer,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# PAGINATION
# ─────────────────────────────────────────────
class StandardPagination(PageNumberPagination):
    page_size            = 20
    page_size_query_param = 'page_size'
    max_page_size        = 100


# ─────────────────────────────────────────────
# PRODUCT VIEWS
# ─────────────────────────────────────────────

class ProductListCreateView(APIView):
    """
    GET  /api/products/  → list of all products
    POST /api/products/  → create a product with variants & sub-variants
    """

    def get(self, request):
        logger.info(f"Product list requested by {request.user}")

        queryset = Products.objects.filter(Active=True)

        # Search by name or code
        search = request.query_params.get('search')
        if search:
            queryset = queryset.filter(
                Q(ProductName__icontains=search) |
                Q(ProductCode__icontains=search)
            )

        serializer = ProductListSerializer(queryset, many=True)
        return Response(serializer.data)

    def post(self, request):
        logger.info(f"Product create requested by {request.user}")

        serializer = ProductCreateSerializer(
            data    = request.data,
            context = {'request': request},
        )
        if serializer.is_valid():
            product = serializer.save()
            return Response(
                ProductDetailSerializer(product).data,
                status=status.HTTP_201_CREATED,
            )

        logger.error(f"Product create failed: {serializer.errors}")
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ProductDetailView(APIView):
    """
    GET    /api/products/{id}/  → product detail with variants & sub-variants
    PUT    /api/products/{id}/  → update product fields
    DELETE /api/products/{id}/  → soft delete (sets Active=False)
    """

    def get_object(self, pk):
        try:
            return Products.objects.prefetch_related(
                'variants__options', 'sub_variants'
            ).get(pk=pk)
        except Products.DoesNotExist:
            return None

    def get(self, request, pk):
        product = self.get_object(pk)
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProductDetailSerializer(product)
        return Response(serializer.data)

    def put(self, request, pk):
        product = self.get_object(pk)
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ProductUpdateSerializer(product, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(ProductDetailSerializer(product).data)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        product = self.get_object(pk)
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Soft delete
        product.Active = False
        product.save()
        logger.info(f"Product {pk} soft-deleted by {request.user}")
        return Response({'message': 'Product deleted.'}, status=status.HTTP_200_OK)


# ─────────────────────────────────────────────
# VARIANT VIEWS
# ─────────────────────────────────────────────

class ProductVariantListCreateView(APIView):
    """
    GET  /api/products/{product_id}/variants/  → list all variants for a product
    POST /api/products/{product_id}/variants/  → add a new variant; regenerate sub-variants
    """

    def get_product(self, product_id):
        try:
            return Products.objects.get(pk=product_id)
        except Products.DoesNotExist:
            return None

    def get(self, request, product_id):
        product = self.get_product(product_id)
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        variants   = ProductVariant.objects.filter(product=product).prefetch_related('options')
        serializer = ProductVariantSerializer(variants, many=True)
        return Response(serializer.data)

    def post(self, request, product_id):
        product = self.get_product(product_id)
        if not product:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = AddVariantSerializer(
            data    = request.data,
            context = {'product': product, 'request': request},
        )
        if serializer.is_valid():
            variant = serializer.save()
            return Response(
                ProductVariantSerializer(variant).data,
                status=status.HTTP_201_CREATED,
            )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class VariantDetailView(APIView):
    """
    PUT    /api/variants/{id}/  → update variant name or options
    DELETE /api/variants/{id}/  → delete variant (cascades sub-variants)
    """

    def get_object(self, pk):
        try:
            return ProductVariant.objects.get(pk=pk)
        except ProductVariant.DoesNotExist:
            return None

    def put(self, request, pk):
        variant = self.get_object(pk)
        if not variant:
            return Response({'error': 'Variant not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Allow updating variant name
        name = request.data.get('name')
        if name:
            variant.name = name
            variant.save()

        return Response(ProductVariantSerializer(variant).data)

    def delete(self, request, pk):
        variant = self.get_object(pk)
        if not variant:
            return Response({'error': 'Variant not found.'}, status=status.HTTP_404_NOT_FOUND)

        # Cascade: sub-variants referencing this variant's options will be affected
        product = variant.product
        variant.delete()

        # Regenerate sub-variants without this variant
        remaining_variants = product.variants.prefetch_related('options')
        all_option_id_lists = [
            list(v.options.values_list('id', flat=True))
            for v in remaining_variants
            if v.options.exists()
        ]

        product.sub_variants.all().delete()
        Products.objects.filter(pk=product.pk).update(TotalStock=0)

        if all_option_id_lists:
            creator = ProductCreateSerializer()
            creator._generate_sub_variants(product, all_option_id_lists)

        return Response({'message': 'Variant deleted and sub-variants regenerated.'})


# ─────────────────────────────────────────────
# SUB-VARIANT VIEW
# ─────────────────────────────────────────────

class SubVariantListView(APIView):
    """
    GET /api/products/{product_id}/subvariants/  → list all sub-variants
    """

    def get(self, request, product_id):
        try:
            product = Products.objects.get(pk=product_id)
        except Products.DoesNotExist:
            return Response({'error': 'Product not found.'}, status=status.HTTP_404_NOT_FOUND)

        sub_variants = SubVariant.objects.filter(product=product)
        serializer   = SubVariantSerializer(sub_variants, many=True)
        return Response(serializer.data)


# ─────────────────────────────────────────────
# STOCK VIEWS
# ─────────────────────────────────────────────

class StockPurchaseView(APIView):
    """
    POST /api/stock/purchase/  → add stock for a sub-variant
    """

    def post(self, request):
        serializer = StockPurchaseSerializer(
            data    = request.data,
            context = {'request': request},
        )
        if serializer.is_valid():
            tx = serializer.save()
            logger.info(
                f"PURCHASE | sub_variant={tx.sub_variant_id} "
                f"qty={tx.quantity} | user={request.user}"
            )
            return Response(
                StockTransactionSerializer(tx).data,
                status=status.HTTP_201_CREATED,
            )

        logger.error(f"Stock purchase failed: {serializer.errors}")
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class StockSaleView(APIView):
    """
    POST /api/stock/sale/  → remove stock for a sub-variant
    """

    def post(self, request):
        serializer = StockSaleSerializer(
            data    = request.data,
            context = {'request': request},
        )
        if serializer.is_valid():
            try:
                tx = serializer.save()
                logger.info(
                    f"SALE | sub_variant={tx.sub_variant_id} "
                    f"qty={tx.quantity} | user={request.user}"
                )
                return Response(
                    StockTransactionSerializer(tx).data,
                    status=status.HTTP_201_CREATED,
                )
            except ValueError as e:
                # Caught from StockTransaction.save() stock guard
                logger.warning(f"Stock sale rejected: {e}")
                return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        logger.error(f"Stock sale failed: {serializer.errors}")
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class StockLevelView(APIView):
    """
    GET /api/stock/  → current stock levels for all sub-variants
    """

    def get(self, request):
        sub_variants = SubVariant.objects.select_related('product').all()

        # Optional filter by product
        product_id = request.query_params.get('product_id')
        if product_id:
            sub_variants = sub_variants.filter(product_id=product_id)

        serializer = SubVariantSerializer(sub_variants, many=True)
        return Response(serializer.data)


class StockReportView(APIView):
    """
    GET /api/stock/report/  → filterable transaction report
    Query params:
        start_date       → e.g. 2024-01-01
        end_date         → e.g. 2024-12-31
        product_id       → UUID
        transaction_type → PURCHASE | SALE
        page             → page number
        page_size        → results per page
    """

    def get(self, request):
        queryset = StockTransaction.objects.select_related(
            'sub_variant__product', 'created_by'
        ).all()

        # ── Filters ──────────────────────────
        start_date       = request.query_params.get('start_date')
        end_date         = request.query_params.get('end_date')
        product_id       = request.query_params.get('product_id')
        transaction_type = request.query_params.get('transaction_type')

        if start_date:
            queryset = queryset.filter(created_at__date__gte=start_date)
        if end_date:
            queryset = queryset.filter(created_at__date__lte=end_date)
        if product_id:
            queryset = queryset.filter(sub_variant__product_id=product_id)
        if transaction_type:
            queryset = queryset.filter(transaction_type=transaction_type.upper())

        # ── Pagination ────────────────────────
        paginator  = StandardPagination()
        page       = paginator.paginate_queryset(queryset, request)
        serializer = StockTransactionSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)