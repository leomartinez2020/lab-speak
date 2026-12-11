from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Custom user model, in place before the first migration (spec section 5)."""
