from typing import Any, cast

from accounts.models import User
from accounts.schemas import (
    AuthSessionOut,
    ErrorOut,
    ForgotPasswordIn,
    LoginIn,
    LogoutIn,
    MessageOut,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenPairOut,
    UpdateProfileIn,
    UserOut,
)
from accounts.services import request_password_reset_otp, reset_password_with_otp
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.db import IntegrityError, transaction
from ninja import Router
from ninja_jwt.authentication import JWTAuth
from ninja_jwt.exceptions import TokenError
from ninja_jwt.settings import api_settings
from ninja_jwt.tokens import RefreshToken

router = Router(tags=["Auth"])


def _issue_token_pair(user: User) -> tuple[str, str]:
    refresh: RefreshToken = cast(Any, RefreshToken).for_user(user)
    return str(refresh.access_token), str(refresh)


@router.post(
    "/register",
    auth=None,
    response={201: AuthSessionOut, 409: ErrorOut},
    summary="Cadastrar nova conta",
)
def register(request, payload: RegisterIn):
    """Cria uma nova conta de usuário e retorna tokens JWT + perfil."""
    if User.objects.filter(email=payload.email).exists():
        return 409, ErrorOut(
            code="EMAIL_IN_USE",
            detail="Já existe uma conta cadastrada com este e-mail.",
        )

    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=payload.email,
                password=payload.password,
                name=payload.name,
                birth_date=payload.birth_date,
            )
            update_last_login(User, user)
    except IntegrityError:
        return 409, ErrorOut(
            code="EMAIL_IN_USE",
            detail="Já existe uma conta cadastrada com este e-mail.",
        )

    access, refresh = _issue_token_pair(user)
    return 201, AuthSessionOut(access=access, refresh=refresh, user=user)


@router.post(
    "/login",
    auth=None,
    response={200: AuthSessionOut, 401: ErrorOut},
    summary="Entrar com e-mail e senha",
)
def login(request, payload: LoginIn):
    """Autentica por e-mail e senha e retorna tokens JWT + perfil do usuário."""
    user = authenticate(request, email=payload.email, password=payload.password)
    if not isinstance(user, User):
        return 401, ErrorOut(
            code="INVALID_CREDENTIALS",
            detail="E-mail ou senha incorretos.",
        )

    update_last_login(User, user)
    access, refresh = _issue_token_pair(user)
    return 200, AuthSessionOut(access=access, refresh=refresh, user=user)


@router.post(
    "/refresh",
    auth=None,
    response={200: TokenPairOut, 401: ErrorOut},
    summary="Renovar par de tokens JWT",
)
def refresh_tokens(request, payload: RefreshIn):
    """Gera um novo access token (e rotaciona o refresh token quando habilitado)."""
    try:
        refresh = RefreshToken(payload.refresh)
        access_token = str(refresh.access_token)

        if api_settings.ROTATE_REFRESH_TOKENS:
            if api_settings.BLACKLIST_AFTER_ROTATION:
                try:
                    refresh.blacklist()
                except AttributeError:
                    pass
            refresh.set_jti()
            refresh.set_exp()
            refresh.set_iat()

        return 200, TokenPairOut(access=access_token, refresh=str(refresh))
    except TokenError:
        return 401, ErrorOut(
            code="INVALID_TOKEN",
            detail="Token de atualização inválido ou expirado.",
        )


@router.post(
    "/logout",
    auth=None,
    response={200: MessageOut, 401: ErrorOut},
    summary="Encerrar sessão (revogar refresh token)",
)
def logout(request, payload: LogoutIn):
    """Adiciona o refresh token à blacklist para encerrar a sessão."""
    try:
        refresh = RefreshToken(payload.refresh)
        refresh.blacklist()
    except TokenError:
        return 401, ErrorOut(
            code="INVALID_TOKEN",
            detail="Token de atualização inválido ou expirado.",
        )

    return 200, MessageOut(detail="Sessão encerrada com sucesso.")


@router.post(
    "/forgot-password",
    auth=None,
    response={200: MessageOut},
    summary="Solicitar código OTP de recuperação de senha",
)
def forgot_password(request, payload: ForgotPasswordIn):
    """Envia um código OTP de 6 dígitos por e-mail quando a conta existe e está ativa."""
    request_password_reset_otp(payload.email)
    return 200, MessageOut(
        detail=(
            "Se o e-mail estiver cadastrado, você receberá um código de 6 dígitos "
            "para redefinir sua senha."
        )
    )


@router.post(
    "/reset-password",
    auth=None,
    response={200: MessageOut, 400: ErrorOut},
    summary="Redefinir senha com código OTP",
)
def reset_password(request, payload: ResetPasswordIn):
    """Valida o código OTP de 6 dígitos, atualiza a senha e revoga sessões JWT."""
    ok, detail = reset_password_with_otp(
        email=payload.email,
        code=payload.code,
        new_password=payload.new_password,
    )
    if not ok:
        return 400, ErrorOut(code="INVALID_OTP", detail=detail)
    return 200, MessageOut(detail=detail)


@router.get(
    "/me",
    auth=JWTAuth(),
    response={200: UserOut},
    summary="Obter perfil do usuário autenticado",
)
def get_me(request):
    """Retorna os dados do perfil do usuário autenticado."""
    return request.auth


@router.patch(
    "/me",
    auth=JWTAuth(),
    response={200: UserOut},
    summary="Atualizar perfil do usuário autenticado",
)
def update_me(request, payload: UpdateProfileIn):
    """Atualiza parcialmente os dados de perfil do usuário autenticado."""
    user: User = request.auth
    updates = payload.model_dump(exclude_unset=True)

    for field_name, value in updates.items():
        setattr(user, field_name, value)

    if updates:
        user.save()

    return user
