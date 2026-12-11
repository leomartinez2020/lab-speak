from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import CategoryViewSet, HealthView, WordViewSet

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("categories", CategoryViewSet, basename="category")
router.register("words", WordViewSet, basename="word")

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    *router.urls,
]
