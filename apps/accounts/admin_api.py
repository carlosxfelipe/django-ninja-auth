from uuid import UUID

from accounts.models import User
from accounts.schemas import (
    AdminResetPasswordIn,
    AdminUpdateUserIn,
    AdminUserListOut,
    AdminUserOut,
    ErrorOut,
    MessageOut,
    RevokeSessionsOut,
)
from accounts.services import (
    calculate_age,
    count_active_sessions,
    filter_users_queryset,
    revoke_user_sessions,
    with_active_session_counts,
)
from django.http import HttpRequest
from ninja import P, QueryEx, Router
from ninja.errors import HttpError
from ninja_jwt.authentication import JWTAuth


class AdminJWTAuth(JWTAuth):
    """JWT authentication restricted to staff or superuser accounts."""

    def authenticate(self, request: HttpRequest, token: str):
        user = super().authenticate(request, token)
        if user is not None and not (
            getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)
        ):
            raise HttpError(403, "Acesso restrito a administradores.")
        return user


router = Router(tags=["Admin - Users"], auth=AdminJWTAuth())


def _serialize_admin_user(
    user: User, active_sessions: int | None = None
) -> AdminUserOut:
    sessions_count = (
        active_sessions
        if active_sessions is not None
        else getattr(user, "_active_sessions_count", None)
    )
    if sessions_count is None:
        sessions_count = count_active_sessions(user)

    return AdminUserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        birth_date=user.birth_date,
        created_at=user.created_at,
        updated_at=user.updated_at,
        is_active=user.is_active,
        is_staff=user.is_staff,
        is_superuser=user.is_superuser,
        last_login=user.last_login,
        age=calculate_age(user.birth_date) if user.birth_date is not None else None,
        active_sessions=sessions_count,
    )


def _get_user_or_404(user_id: UUID) -> User | None:
    return with_active_session_counts(User.objects.filter(pk=user_id)).first()


@router.get(
    "",
    response={200: AdminUserListOut},
    summary="Listar usuários (admin)",
)
def list_users(
    request,
    q: str | None = None,
    is_active: bool | None = None,
    is_staff: bool | None = None,
    is_superuser: bool | None = None,
    limit: QueryEx[int, P(ge=1, le=100)] = 20,
    offset: QueryEx[int, P(ge=0)] = 0,
):
    """Lista usuários com busca, filtros administrativos e paginação."""
    qs = filter_users_queryset(
        User.objects.all(),
        q=q,
        is_active=is_active,
        is_staff=is_staff,
        is_superuser=is_superuser,
    )

    total = qs.count()
    users = list(with_active_session_counts(qs)[offset : offset + limit])
    return AdminUserListOut(
        total=total,
        limit=limit,
        offset=offset,
        items=[_serialize_admin_user(user) for user in users],
    )


@router.get(
    "/{user_id}",
    response={200: AdminUserOut, 404: ErrorOut},
    summary="Detalhar usuário (admin)",
)
def get_user_detail(request, user_id: UUID):
    """Retorna detalhes administrativos de um usuário."""
    user = _get_user_or_404(user_id)
    if user is None:
        return 404, ErrorOut(code="USER_NOT_FOUND", detail="Usuário não encontrado.")
    return 200, _serialize_admin_user(user)


@router.patch(
    "/{user_id}",
    response={200: AdminUserOut, 400: ErrorOut, 404: ErrorOut},
    summary="Atualizar usuário e permissões (admin)",
)
def update_user_admin(request, user_id: UUID, payload: AdminUpdateUserIn):
    """Atualiza perfil e flags administrativas de um usuário."""
    user = _get_user_or_404(user_id)
    if user is None:
        return 404, ErrorOut(code="USER_NOT_FOUND", detail="Usuário não encontrado.")

    updates = payload.model_dump(exclude_unset=True)
    actor: User = request.auth
    if user.pk == actor.pk and (
        updates.get("is_active") is False
        or updates.get("is_staff") is False
        or updates.get("is_superuser") is False
    ):
        return 400, ErrorOut(
            code="SELF_MODIFICATION_NOT_ALLOWED",
            detail="Não é permitido remover seu próprio acesso administrativo.",
        )

    for field_name, value in updates.items():
        setattr(user, field_name, value)

    if updates:
        user.save()
        if updates.get("is_active") is False:
            revoke_user_sessions([user])

    return 200, _serialize_admin_user(user, active_sessions=count_active_sessions(user))


@router.post(
    "/{user_id}/reset-password",
    response={200: MessageOut, 404: ErrorOut},
    summary="Redefinir senha do usuário (admin)",
)
def reset_user_password(request, user_id: UUID, payload: AdminResetPasswordIn):
    """Redefine a senha de um usuário e opcionalmente revoga suas sessões."""
    user = User.objects.filter(pk=user_id).first()
    if user is None:
        return 404, ErrorOut(code="USER_NOT_FOUND", detail="Usuário não encontrado.")

    user.set_password(payload.new_password)
    user.save(update_fields=["password", "updated_at"])

    if payload.revoke_sessions:
        revoke_user_sessions([user])

    return 200, MessageOut(detail="Senha redefinida com sucesso.")


@router.post(
    "/{user_id}/revoke-sessions",
    response={200: RevokeSessionsOut, 404: ErrorOut},
    summary="Revogar sessões JWT do usuário (admin)",
)
def revoke_sessions_endpoint(request, user_id: UUID):
    """Coloca todos os refresh tokens do usuário na blacklist."""
    user = User.objects.filter(pk=user_id).first()
    if user is None:
        return 404, ErrorOut(code="USER_NOT_FOUND", detail="Usuário não encontrado.")

    revoked_count = revoke_user_sessions([user])
    return 200, RevokeSessionsOut(
        revoked_count=revoked_count,
        detail=f"{revoked_count} sessão(ões) revogada(s).",
    )


@router.delete(
    "/{user_id}",
    response={200: MessageOut, 400: ErrorOut, 404: ErrorOut},
    summary="Excluir usuário (admin)",
)
def delete_user_admin(request, user_id: UUID):
    """Exclui um usuário (bloqueia autoexclusão)."""
    user = User.objects.filter(pk=user_id).first()
    if user is None:
        return 404, ErrorOut(code="USER_NOT_FOUND", detail="Usuário não encontrado.")

    actor: User = request.auth
    if user.pk == actor.pk:
        return 400, ErrorOut(
            code="SELF_DELETE_NOT_ALLOWED",
            detail="Você não pode excluir sua própria conta administrativa.",
        )

    user.delete()
    return 200, MessageOut(detail="Usuário excluído com sucesso.")
