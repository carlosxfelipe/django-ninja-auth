from typing import Any, ClassVar

from accounts.models import User, normalize_email_address
from accounts.schemas import validate_birth_date_value, validate_name_value
from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    BaseUserCreationForm,
    UserChangeForm,
)
from django.core.exceptions import ValidationError


def _validate_profile_cleaned_data(cleaned_data: dict[str, Any]) -> dict[str, Any]:
    name = cleaned_data.get("name")
    if name is not None:
        try:
            cleaned_data["name"] = validate_name_value(name)
        except ValueError as exc:
            raise ValidationError({"name": str(exc)}) from exc

    birth_date = cleaned_data.get("birth_date")
    if birth_date is not None:
        try:
            cleaned_data["birth_date"] = validate_birth_date_value(birth_date)
        except ValueError as exc:
            raise ValidationError({"birth_date": str(exc)}) from exc

    return cleaned_data


class CustomUserCreationForm(BaseUserCreationForm):
    class Meta(BaseUserCreationForm.Meta):
        model = User
        fields: ClassVar[tuple[str, ...]] = (
            "email",
            "name",
            "birth_date",
        )
        labels: ClassVar[dict[str, str]] = {
            "email": "E-mail",
            "name": "Nome",
            "birth_date": "Data de nascimento",
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "birth_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def clean_email(self) -> str:
        email = normalize_email_address(self.cleaned_data.get("email", ""))
        if User.objects.filter(email=email).exists():
            raise self.instance.unique_error_message(User, ["email"])
        return email

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        return _validate_profile_cleaned_data(cleaned or {})


class CustomUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"

    def clean_email(self) -> str:
        email = normalize_email_address(self.cleaned_data.get("email", ""))
        qs = User.objects.filter(email=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise self.instance.unique_error_message(User, ["email"])
        return email


class PanelAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "E-mail"
        self.fields["username"].widget.attrs.update(
            {"placeholder": "admin@example.com", "autocomplete": "email"}
        )
        self.fields["password"].label = "Senha"
        self.fields["password"].widget.attrs.update(
            {"autocomplete": "current-password"}
        )


class PanelUserEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = (
            "name",
            "birth_date",
            "is_active",
            "is_staff",
            "is_superuser",
        )
        labels: ClassVar[dict[str, str]] = {
            "name": "Nome",
            "birth_date": "Data de nascimento",
            "is_active": "Conta ativa",
            "is_staff": "Acesso de equipe (staff)",
            "is_superuser": "Superusuário",
        }
        widgets: ClassVar[dict[str, forms.Widget]] = {
            "birth_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        return _validate_profile_cleaned_data(cleaned or {})


class PanelResetPasswordForm(forms.Form):
    new_password = forms.CharField(
        label="Nova senha",
        min_length=6,
        max_length=128,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    revoke_sessions = forms.BooleanField(
        label="Revogar todas as sessões JWT ativas",
        required=False,
        initial=True,
    )

    def clean_new_password(self) -> str:
        value = self.cleaned_data.get("new_password", "")
        if not value.strip():
            raise ValidationError("A senha não pode conter apenas espaços.")
        return value
