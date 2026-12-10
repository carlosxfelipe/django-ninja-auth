import uuid
from typing import ClassVar

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models


def normalize_email_address(email: str) -> str:
    """Trim whitespace and lowercase the entire email address."""
    return email.strip().lower()


class UserManager(BaseUserManager["User"]):
    """Custom manager using normalized email as the unique login identifier."""

    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        if not email:
            return ""
        return normalize_email_address(email)

    def create_user(
        self,
        email: str,
        password: str | None = None,
        **extra_fields,
    ) -> User:
        if not email or not email.strip():
            raise ValueError("O e-mail é obrigatório.")

        normalized_email = self.normalize_email(email)
        user = self.model(email=normalized_email, **extra_fields)
        if password is not None:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(
        self,
        email: str,
        password: str | None = None,
        **extra_fields,
    ) -> User:
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("name", "Admin")

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser deve ter is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser deve ter is_superuser=True.")

        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Generic application user account with UUID primary key and email login."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # ty: ignore[incompatible-attribute-override]
    email = models.EmailField(unique=True, max_length=254)
    name = models.CharField(max_length=150)
    birth_date = models.DateField(null=True, blank=True)

    is_active: models.BooleanField[bool, bool] = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["name"]

    class Meta:
        db_table = "accounts_user"
        verbose_name = "Usuário"
        verbose_name_plural = "Usuários"
        ordering: ClassVar[list[str]] = ["-created_at"]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = normalize_email_address(self.email)
        if self.name:
            self.name = self.name.strip()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.email


class PasswordResetOTP(models.Model):
    """Single-use hashed 6-digit OTP for password recovery."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="password_reset_otps",
    )
    code_hash = models.CharField(max_length=255)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_password_reset_otp"
        verbose_name = "Código de recuperação"
        verbose_name_plural = "Códigos de recuperação"
        ordering: ClassVar[list[str]] = ["-created_at"]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["user", "-created_at"], name="accounts_otp_user_idx"),
        ]

    def __str__(self) -> str:
        return f"OTP({self.user.email}, expires_at={self.expires_at.isoformat()})"
