from django.db.models import Q, QuerySet

from .serializers import WordFilterSerializer


def filter_words(queryset: QuerySet, params) -> QuerySet:
    """Apply the /words/ query parameters. Invalid values raise a 400 ValidationError."""
    serializer = WordFilterSerializer(data=params)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    if category := data.get("category"):
        queryset = queryset.filter(category__slug=category)
    if difficulty := data.get("difficulty"):
        queryset = queryset.filter(difficulty=difficulty)
    if search := (data.get("search") or "").strip():
        queryset = queryset.filter(
            Q(text__icontains=search)
            | Q(respelling__icontains=search)
            | Q(definition__icontains=search)
        )
    return queryset
