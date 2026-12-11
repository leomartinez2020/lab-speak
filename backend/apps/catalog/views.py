from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import filter_words
from .models import Category, Word
from .serializers import (
    CategorySerializer,
    WordDetailSerializer,
    WordFilterSerializer,
    WordListSerializer,
)


class CategoryViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Categories with the number of published words in each."""

    serializer_class = CategorySerializer
    pagination_class = None
    queryset = Category.objects.annotate(
        word_count=Count("words", filter=Q(words__is_published=True))
    ).order_by("name")


class WordViewSet(viewsets.ReadOnlyModelViewSet):
    """Published words. Unpublished words are never returned."""

    lookup_field = "slug"

    def get_queryset(self):
        queryset = Word.objects.filter(is_published=True).select_related("category")
        if self.action == "list":
            queryset = filter_words(queryset, self.request.query_params)
        return queryset.order_by("text")

    def get_serializer_class(self):
        return WordDetailSerializer if self.action == "retrieve" else WordListSerializer

    @extend_schema(parameters=[WordFilterSerializer])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


class HealthView(APIView):
    """Liveness check. Touches no database, and is never throttled."""

    throttle_classes = []

    @extend_schema(
        responses=inline_serializer("Health", fields={"status": serializers.CharField()})
    )
    def get(self, request):
        return Response({"status": "ok"})
