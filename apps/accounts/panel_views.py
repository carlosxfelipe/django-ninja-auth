from functools import wraps

from accounts.forms import (
    CustomUserCreationForm,
    PanelAuthenticationForm,
    PanelResetPasswordForm,
    PanelUserEditForm,
)
from accounts.models import PasswordResetOTP, User
from accounts.services import (
    calculate_age,
    count_active_sessions,
    filter_users_queryset,
    request_password_reset_otp,
    revoke_user_sessions,
    with_active_session_counts,
)
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import LoginView, redirect_to_login
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST
from ninja_jwt.token_blacklist.models import OutstandingToken


def _parse_optional_bool(raw: str | None) -> bool | None:
    if raw == "true":
        return True
    if raw == "false":
        return False
    return None


def staff_panel_required(view_func):
    """Require an authenticated staff or superuser session for panel views."""

    @wraps(view_func)
    def wrapped(request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not request.user.is_authenticated:
            return redirect_to_login(
                request.get_full_path(),
                login_url=str(reverse_lazy("panel:login")),
            )
        if not isinstance(request.user, User) or not (
            request.user.is_staff or request.user.is_superuser
        ):
            return render(
                request,
                "accounts/panel/forbidden.html",
                status=403,
            )
        return view_func(request, *args, **kwargs)

    return wrapped


class PanelLoginView(LoginView):
    template_name = "accounts/panel/login.html"
    authentication_form = PanelAuthenticationForm
    redirect_authenticated_user = True
    next_page = "panel:user_list"


@staff_panel_required
def panel_index(request: HttpRequest) -> HttpResponse:
    return redirect("panel:user_list")


@staff_panel_required
def user_list(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    is_active_raw = request.GET.get("is_active", "")
    is_staff_raw = request.GET.get("is_staff", "")
    is_superuser_raw = request.GET.get("is_superuser", "")

    qs = filter_users_queryset(
        User.objects.all(),
        q=q or None,
        is_active=_parse_optional_bool(is_active_raw),
        is_staff=_parse_optional_bool(is_staff_raw),
        is_superuser=_parse_optional_bool(is_superuser_raw),
    )
    qs = with_active_session_counts(qs)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    user_rows = [
        {
            "user": user,
            "age": calculate_age(user.birth_date)
            if user.birth_date is not None
            else None,
            "active_sessions": getattr(user, "_active_sessions_count", 0),
        }
        for user in page_obj.object_list
    ]

    context = {
        "page_obj": page_obj,
        "user_rows": user_rows,
        "total_users": paginator.count,
        "q": q,
        "is_active": is_active_raw,
        "is_staff": is_staff_raw,
        "is_superuser": is_superuser_raw,
    }
    return render(request, "accounts/panel/user_list.html", context)


@staff_panel_required
def user_create(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            created_user = form.save()
            messages.success(
                request, f"Usuário {created_user.email} criado com sucesso."
            )
            return redirect("panel:user_detail", user_id=created_user.id)
    else:
        form = CustomUserCreationForm()

    return render(
        request,
        "accounts/panel/user_create.html",
        {"form": form},
    )


@staff_panel_required
def user_detail(request: HttpRequest, user_id) -> HttpResponse:
    target_user = get_object_or_404(User, pk=user_id)

    if request.method == "POST":
        form = PanelUserEditForm(request.POST, instance=target_user)
        if form.is_valid():
            is_self = target_user.pk == request.user.pk
            if is_self and (
                not form.cleaned_data.get("is_active", True)
                or not form.cleaned_data.get("is_staff", True)
                or not form.cleaned_data.get("is_superuser", True)
            ):
                messages.error(
                    request,
                    "Não é permitido remover seu próprio acesso administrativo.",
                )
                return redirect("panel:user_detail", user_id=target_user.id)

            updated_user = form.save()
            if not updated_user.is_active:
                revoked = revoke_user_sessions([updated_user])
                messages.warning(
                    request,
                    f"Usuário atualizado e desativado ({revoked} sessão(ões) revogada(s)).",
                )
            else:
                messages.success(request, "Dados do usuário atualizados com sucesso.")
            return redirect("panel:user_detail", user_id=target_user.id)
    else:
        form = PanelUserEditForm(instance=target_user)

    tokens = list(
        OutstandingToken.objects.filter(user=target_user)
        .select_related("blacklistedtoken")
        .order_by("-created_at")
    )
    now = timezone.now()
    token_rows = [
        {
            "jti": token.jti,
            "created_at": token.created_at,
            "expires_at": token.expires_at,
            "is_blacklisted": hasattr(token, "blacklistedtoken"),
            "is_expired": token.expires_at <= now,
        }
        for token in tokens
    ]

    otp_max_attempts = int(getattr(settings, "PASSWORD_RESET_OTP_MAX_ATTEMPTS", 5))
    otps = list(
        PasswordResetOTP.objects.filter(user=target_user).order_by("-created_at")[:10]
    )
    otp_rows = []
    for otp in otps:
        if otp.used_at is not None:
            status = "locked" if otp.attempts >= otp_max_attempts else "used"
        elif otp.expires_at <= now:
            status = "expired"
        else:
            status = "active"
        otp_rows.append(
            {
                "created_at": otp.created_at,
                "expires_at": otp.expires_at,
                "attempts": otp.attempts,
                "max_attempts": otp_max_attempts,
                "used_at": otp.used_at,
                "status": status,
            }
        )

    context = {
        "target_user": target_user,
        "form": form,
        "password_form": PanelResetPasswordForm(),
        "token_rows": token_rows,
        "otp_rows": otp_rows,
        "active_sessions": count_active_sessions(target_user),
        "age": calculate_age(target_user.birth_date)
        if target_user.birth_date is not None
        else None,
        "is_self": target_user.pk == request.user.pk,
    }
    return render(request, "accounts/panel/user_detail.html", context)


@staff_panel_required
@require_POST
def user_reset_password(request: HttpRequest, user_id) -> HttpResponse:
    target_user = get_object_or_404(User, pk=user_id)
    form = PanelResetPasswordForm(request.POST)

    if form.is_valid():
        target_user.set_password(form.cleaned_data["new_password"])
        target_user.save(update_fields=["password", "updated_at"])
        if form.cleaned_data.get("revoke_sessions"):
            revoked = revoke_user_sessions([target_user])
            messages.success(
                request,
                f"Senha redefinida com sucesso ({revoked} sessão(ões) revogada(s)).",
            )
        else:
            messages.success(request, "Senha redefinida com sucesso.")
    else:
        for errors in form.errors.values():
            for err in errors:
                messages.error(request, str(err))

    return redirect("panel:user_detail", user_id=target_user.id)


@staff_panel_required
@require_POST
def user_revoke_sessions(request: HttpRequest, user_id) -> HttpResponse:
    target_user = get_object_or_404(User, pk=user_id)
    revoked_count = revoke_user_sessions([target_user])
    messages.success(request, f"{revoked_count} sessão(ões) JWT revogada(s).")
    return redirect("panel:user_detail", user_id=target_user.id)


@staff_panel_required
@require_POST
def user_send_otp(request: HttpRequest, user_id) -> HttpResponse:
    target_user = get_object_or_404(User, pk=user_id)
    if not target_user.is_active:
        messages.error(
            request,
            "Usuário inativo não pode receber código OTP de recuperação.",
        )
        return redirect("panel:user_detail", user_id=target_user.id)

    code = request_password_reset_otp(target_user.email)
    if settings.DEBUG and code:
        messages.success(
            request,
            f"Código OTP enviado para {target_user.email} (dev: {code}).",
        )
    else:
        messages.success(request, f"Código OTP enviado para {target_user.email}.")
    return redirect("panel:user_detail", user_id=target_user.id)


@staff_panel_required
@require_POST
def user_delete(request: HttpRequest, user_id) -> HttpResponse:
    target_user = get_object_or_404(User, pk=user_id)
    if target_user.pk == request.user.pk:
        messages.error(
            request, "Você não pode excluir sua própria conta administrativa."
        )
        return redirect("panel:user_detail", user_id=target_user.id)

    deleted_email = target_user.email
    target_user.delete()
    messages.success(request, f"Usuário {deleted_email} excluído com sucesso.")
    return redirect(reverse("panel:user_list"))
