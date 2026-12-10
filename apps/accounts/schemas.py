import re
from datetime import date, datetime
from typing import ClassVar
from uuid import UUID

from accounts.models import normalize_email_address
from accounts.services import calculate_age
from ninja import Schema
from pydantic import EmailStr, Field, field_validator, model_validator

MIN_AGE_YEARS = 14
MAX_AGE_YEARS = 100


def validate_name_value(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 2:
        raise ValueError("Informe seu nome (mínimo 2 caracteres).")
    if len(cleaned) > 150:
        raise ValueError("O nome deve ter no máximo 150 caracteres.")
    return cleaned


def validate_birth_date_value(value: date) -> date:
    age = calculate_age(value)
    if age < MIN_AGE_YEARS or age > MAX_AGE_YEARS:
        raise ValueError(
            f"Informe uma data válida (idade entre {MIN_AGE_YEARS} e {MAX_AGE_YEARS} anos)."
        )
    return value


def validate_password_value(value: str) -> str:
    if not value.strip():
        raise ValueError("A senha não pode conter apenas espaços.")
    return value


class RegisterIn(Schema):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    name: str
    birth_date: date | None = None

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return normalize_email_address(value)

    @field_validator("password", mode="after")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_value(value)

    @field_validator("name", mode="after")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return validate_name_value(value)

    @field_validator("birth_date", mode="after")
    @classmethod
    def validate_birth_date(cls, value: date | None) -> date | None:
        if value is None:
            return None
        return validate_birth_date_value(value)


class LoginIn(Schema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return normalize_email_address(value)


class RefreshIn(Schema):
    refresh: str = Field(min_length=1)


class LogoutIn(Schema):
    refresh: str = Field(min_length=1)


class ForgotPasswordIn(Schema):
    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return normalize_email_address(value)


class ResetPasswordIn(Schema):
    email: EmailStr
    code: str = Field(min_length=1, max_length=16)
    new_password: str = Field(min_length=6, max_length=128)

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return normalize_email_address(value)

    @field_validator("code", mode="after")
    @classmethod
    def validate_code(cls, value: str) -> str:
        cleaned = re.sub(r"\s+", "", value)
        if not re.fullmatch(r"\d{6}", cleaned):
            raise ValueError("Informe o código numérico de 6 dígitos.")
        return cleaned

    @field_validator("new_password", mode="after")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return validate_password_value(value)


class UpdateProfileIn(Schema):
    _non_nullable_fields: ClassVar[frozenset[str]] = frozenset({"name"})

    name: str | None = None
    birth_date: date | None = None

    @model_validator(mode="after")
    def reject_null_fields(self) -> UpdateProfileIn:
        for field_name in self.model_fields_set & self._non_nullable_fields:
            if getattr(self, field_name) is None:
                raise ValueError(f"O campo '{field_name}' não pode ser nulo.")
        return self

    @field_validator("name", mode="after")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_name_value(value)

    @field_validator("birth_date", mode="after")
    @classmethod
    def validate_birth_date(cls, value: date | None) -> date | None:
        if value is None:
            return None
        return validate_birth_date_value(value)


class UserOut(Schema):
    id: UUID
    email: EmailStr
    name: str
    birth_date: date | None
    created_at: datetime
    updated_at: datetime


class TokenPairOut(Schema):
    access: str
    refresh: str


class AuthSessionOut(Schema):
    access: str
    refresh: str
    user: UserOut


class MessageOut(Schema):
    detail: str


class ErrorOut(Schema):
    code: str
    detail: str


class AdminUserOut(UserOut):
    is_active: bool
    is_staff: bool
    is_superuser: bool
    last_login: datetime | None
    age: int | None
    active_sessions: int


class AdminUserListOut(Schema):
    total: int
    limit: int
    offset: int
    items: list[AdminUserOut]


class AdminUpdateUserIn(UpdateProfileIn):
    _non_nullable_fields: ClassVar[frozenset[str]] = frozenset(
        {"name", "is_active", "is_staff", "is_superuser"}
    )

    is_active: bool | None = None
    is_staff: bool | None = None
    is_superuser: bool | None = None


class AdminResetPasswordIn(Schema):
    new_password: str = Field(min_length=6, max_length=128)
    revoke_sessions: bool = True

    @field_validator("new_password", mode="after")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_value(value)


class RevokeSessionsOut(Schema):
    revoked_count: int
    detail: str
