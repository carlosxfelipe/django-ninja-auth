import csv

from accounts.forms import CustomUserChangeForm, CustomUserCreationForm
from accounts.models import User
from accounts.services import (
    calculate_age,
    revoke_user_sessions,
    with_active_session_counts,
)
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.http import HttpRequest, HttpResponse
from ninja_jwt.token_blacklist.models import OutstandingToken


class OutstandingTokenInline(admin.TabularInline):
    model = OutstandingToken
    extra = 0
    can_delete = False
    fields = ("jti", "created_at", "expires_at", "is_blacklisted")
    readonly_fields = ("jti", "created_at", "expires_at", "is_blacklisted")
    verbose_name = "Sessão JWT"
    verbose_name_plural = "Sessões JWT (Refresh Tokens)"

    def has_add_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        return False

    @admin.display(boolean=True, description="Revogado")
    def is_blacklisted(self, obj: OutstandingToken) -> bool:
        return hasattr(obj, "blacklistedtoken")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = CustomUserChangeForm
    add_form = CustomUserCreationForm

    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    list_display = (
        "email",
        "name",
        "age_display",
        "active_sessions_display",
        "is_active",
        "is_staff",
        "is_superuser",
        "last_login",
        "created_at",
    )
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("email", "name")
    readonly_fields = ("id", "created_at", "updated_at", "last_login")
    inlines = (OutstandingTokenInline,)
    actions = (
        "activate_users",
        "deactivate_users",
        "grant_staff",
        "revoke_staff",
        "revoke_jwt_sessions",
        "export_users_csv",
    )

    fieldsets = (
        (None, {"fields": ("id", "email", "password")}),
        (
            "Perfil",
            {
                "fields": (
                    "name",
                    "birth_date",
                )
            },
        ),
        (
            "Permissões",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Datas", {"fields": ("last_login", "created_at", "updated_at")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "name",
                    "birth_date",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    def get_queryset(self, request):
        return with_active_session_counts(super().get_queryset(request))

    @admin.display(description="Idade")
    def age_display(self, obj: User) -> str:
        if obj.birth_date is None:
            return "—"
        return f"{calculate_age(obj.birth_date)} anos"

    @admin.display(description="Sessões ativas", ordering="_active_sessions_count")
    def active_sessions_display(self, obj: User) -> int:
        return getattr(obj, "_active_sessions_count", 0)

    @admin.action(description="Ativar contas selecionadas")
    def activate_users(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(
            request,
            f"{updated} conta(s) ativada(s).",
            messages.SUCCESS,
        )

    @admin.action(description="Desativar contas selecionadas")
    def deactivate_users(self, request, queryset):
        safe_qs = queryset.exclude(pk=request.user.pk)
        updated = safe_qs.update(is_active=False)
        revoked = revoke_user_sessions(safe_qs)
        self.message_user(
            request,
            f"{updated} conta(s) desativada(s) e {revoked} token(s) revogado(s).",
            messages.WARNING,
        )

    @admin.action(description="Conceder acesso de equipe (is_staff)")
    def grant_staff(self, request, queryset):
        updated = queryset.update(is_staff=True)
        self.message_user(
            request,
            f"{updated} usuário(s) atualizado(s) com is_staff=True.",
            messages.SUCCESS,
        )

    @admin.action(description="Remover acesso de equipe (is_staff)")
    def revoke_staff(self, request, queryset):
        safe_qs = queryset.exclude(pk=request.user.pk)
        updated = safe_qs.update(is_staff=False)
        self.message_user(
            request,
            f"{updated} usuário(s) atualizado(s) com is_staff=False.",
            messages.WARNING,
        )

    @admin.action(description="Revogar sessões JWT dos usuários selecionados")
    def revoke_jwt_sessions(self, request, queryset):
        revoked = revoke_user_sessions(queryset)
        self.message_user(
            request,
            f"{revoked} sessão(ões) JWT revogada(s).",
            messages.SUCCESS,
        )

    @admin.action(description="Exportar usuários selecionados para CSV")
    def export_users_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="users.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "id",
                "email",
                "name",
                "birth_date",
                "is_active",
                "is_staff",
                "is_superuser",
                "last_login",
                "created_at",
            ]
        )
        for user in queryset.order_by("-created_at"):
            writer.writerow(
                [
                    str(user.id),
                    user.email,
                    user.name,
                    user.birth_date.isoformat() if user.birth_date else "",
                    user.is_active,
                    user.is_staff,
                    user.is_superuser,
                    user.last_login.isoformat() if user.last_login else "",
                    user.created_at.isoformat(),
                ]
            )
        return response
