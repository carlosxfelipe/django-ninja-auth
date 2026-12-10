from typing import Any

from accounts.models import normalize_email_address
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import AbstractBaseUser
from django.http import HttpRequest


class EmailBackend(ModelBackend):
    """Authenticate using normalized email address regardless of case or surrounding spaces."""

    def authenticate(
        self,
        request: HttpRequest | None,
        username: str | None = None,
        password: str | None = None,
        **kwargs: Any,
    ) -> AbstractBaseUser | None:
        email = kwargs.get("email") or username
        if not email or password is None:
            return None

        UserModel = get_user_model()
        normalized = normalize_email_address(email)

        try:
            user = UserModel._default_manager.get(email=normalized)
        except UserModel.DoesNotExist:
            # Run the default password hasher once to reduce timing differences.
            UserModel().set_password(password)
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
