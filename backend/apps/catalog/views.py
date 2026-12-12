from django.conf import settings
from django.db.models import Count, Prefetch, Q
from django.http import FileResponse, Http404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import filter_words
from .models import AudioAsset, Category, Word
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
        if self.action == "retrieve":
            queryset = queryset.prefetch_related(
                Prefetch(
                    "audio_assets",
                    queryset=AudioAsset.objects.filter(status=AudioAsset.Status.APPROVED),
                    to_attr="approved_audio",
                )
            )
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


def dev_audio(request, key: str):
    """Serve fake-storage audio in local development only (DEBUG and AUDIO_STORAGE=fake)."""
    if not settings.DEBUG or settings.AUDIO_STORAGE != "fake":
        raise Http404
    from services.storage import LocalFakeStorage

    storage = LocalFakeStorage(settings.LOCAL_AUDIO_ROOT)
    try:
        path = storage.path(key)
    except ValueError as error:
        raise Http404 from error
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="audio/wav")
