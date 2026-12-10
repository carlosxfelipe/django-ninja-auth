import secrets
from datetime import date, timedelta

from accounts.models import PasswordResetOTP, User, normalize_email_address
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.utils import timezone
from ninja_jwt.token_blacklist.models import BlacklistedToken, OutstandingToken


def calculate_age(birth_date: date, reference_date: date | None = None) -> int:
    """Return full years of age for the given birth date."""
    ref = reference_date or timezone.localdate()
    age = ref.year - birth_date.year
    if (ref.month, ref.day) < (birth_date.month, birth_date.day):
        age -= 1
    return age


def active_tokens_for_users(users: QuerySet[User] | list[User]):
    """Return non-expired, non-blacklisted refresh tokens belonging to users."""
    return OutstandingToken.objects.filter(
        user__in=users,
        expires_at__gt=timezone.now(),
        blacklistedtoken__isnull=True,
    )


def count_active_sessions(user: User) -> int:
    """Count active refresh tokens for a single user."""
    return active_tokens_for_users([user]).count()


def with_active_session_counts(qs: QuerySet[User]) -> QuerySet[User]:
    """Annotate each user row with its count of active JWT sessions."""
    return qs.annotate(
        _active_sessions_count=Count(
            "outstandingtoken",
            filter=Q(
                outstandingtoken__expires_at__gt=timezone.now(),
                outstandingtoken__blacklistedtoken__isnull=True,
            ),
            distinct=True,
        )
    ).order_by("-created_at")


def filter_users_queryset(
    qs: QuerySet[User],
    *,
    q: str | None = None,
    is_active: bool | None = None,
    is_staff: bool | None = None,
    is_superuser: bool | None = None,
) -> QuerySet[User]:
    """Filter users by search term and administrative flags."""
    if q and q.strip():
        term = q.strip()
        qs = qs.filter(Q(email__icontains=term) | Q(name__icontains=term))
    if is_active is not None:
        qs = qs.filter(is_active=is_active)
    if is_staff is not None:
        qs = qs.filter(is_staff=is_staff)
    if is_superuser is not None:
        qs = qs.filter(is_superuser=is_superuser)
    return qs


def revoke_user_sessions(users: QuerySet[User] | list[User]) -> int:
    """Blacklist all non-blacklisted refresh tokens for the given users."""
    tokens = list(
        OutstandingToken.objects.filter(
            user__in=users,
            blacklistedtoken__isnull=True,
        )
    )
    if not tokens:
        return 0
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in tokens],
        ignore_conflicts=True,
    )
    return len(tokens)


def generate_otp_code() -> str:
    """Return a cryptographically random 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def request_password_reset_otp(email: str) -> str | None:
    """Create a fresh 6-digit password reset OTP, send it by email, and return the code."""
    normalized = normalize_email_address(email)
    user = User.objects.filter(email=normalized, is_active=True).first()
    if user is None:
        return None

    expiry_minutes = int(getattr(settings, "PASSWORD_RESET_OTP_EXPIRY_MINUTES", 15))
    now = timezone.now()
    code = generate_otp_code()

    with transaction.atomic():
        PasswordResetOTP.objects.filter(user=user, used_at__isnull=True).update(
            used_at=now
        )
        PasswordResetOTP.objects.create(
            user=user,
            code_hash=make_password(code),
            expires_at=now + timedelta(minutes=expiry_minutes),
        )

    from_email = str(
        getattr(
            settings,
            "DEFAULT_FROM_EMAIL",
            "Django Ninja Auth <noreply@example.local>",
        )
    )
    send_mail(
        subject="Código de recuperação de senha",
        message=(
            f"Olá, {user.name}!\n\n"
            f"Use o código abaixo para redefinir sua senha:\n\n"
            f"    {code}\n\n"
            f"Este código expira em {expiry_minutes} minutos e pode ser usado apenas uma vez.\n"
            f"Se você não solicitou a recuperação de senha, ignore este e-mail."
        ),
        from_email=from_email,
        recipient_list=[user.email],
        fail_silently=False,
    )
    return code


def reset_password_with_otp(
    *,
    email: str,
    code: str,
    new_password: str,
) -> tuple[bool, str]:
    """Validate an active OTP for email, update the user password, and revoke sessions."""
    normalized = normalize_email_address(email)
    max_attempts = int(getattr(settings, "PASSWORD_RESET_OTP_MAX_ATTEMPTS", 5))
    now = timezone.now()

    with transaction.atomic():
        user = User.objects.filter(email=normalized, is_active=True).first()
        if user is None:
            return False, "Código inválido ou expirado. Solicite um novo código."

        otp = (
            PasswordResetOTP.objects.select_for_update()
            .filter(user=user, used_at__isnull=True)
            .order_by("-created_at")
            .first()
        )
        if otp is None:
            return False, "Código inválido ou expirado. Solicite um novo código."

        if otp.expires_at <= now or otp.attempts >= max_attempts:
            otp.used_at = now
            otp.save(update_fields=["used_at"])
            return False, "Código inválido ou expirado. Solicite um novo código."

        if not check_password(code, otp.code_hash):
            otp.attempts += 1
            update_fields = ["attempts"]
            if otp.attempts >= max_attempts:
                otp.used_at = now
                update_fields.append("used_at")
            otp.save(update_fields=update_fields)
            return False, "Código inválido ou expirado. Solicite um novo código."

        otp.used_at = now
        otp.save(update_fields=["used_at"])
        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        revoke_user_sessions([user])

    return True, "Senha redefinida com sucesso."
