from accounts.models import User
from django.core.management.base import BaseCommand

DEFAULT_SUPERUSER_EMAIL = "admin@example.com"
DEFAULT_SUPERUSER_PASSWORD = "password123"


class Command(BaseCommand):
    help = "Cria (ou promove) o superuser padrão para acesso ao Django Admin."

    def handle(self, *args, **options):
        existing = User.objects.filter(email=DEFAULT_SUPERUSER_EMAIL).first()
        if existing is not None:
            changed = False
            if (
                not existing.is_staff
                or not existing.is_superuser
                or not existing.is_active
            ):
                existing.is_staff = True
                existing.is_superuser = True
                existing.is_active = True
                existing.save(
                    update_fields=[
                        "is_staff",
                        "is_superuser",
                        "is_active",
                        "updated_at",
                    ]
                )
                changed = True

            if changed:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Usuário existente promovido a superuser: {DEFAULT_SUPERUSER_EMAIL}"
                    )
                )
            else:
                self.stdout.write(f"Superuser já existe: {DEFAULT_SUPERUSER_EMAIL}")
            return

        User.objects.create_superuser(
            email=DEFAULT_SUPERUSER_EMAIL,
            password=DEFAULT_SUPERUSER_PASSWORD,
            name="Admin",
        )
        self.stdout.write(
            self.style.SUCCESS(f"Superuser criado: {DEFAULT_SUPERUSER_EMAIL}")
        )
