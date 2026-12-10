from accounts.models import User, normalize_email_address
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Promove ou remove permissões de superuser/staff de um usuário pelo e-mail."

    def add_arguments(self, parser):
        parser.add_argument("email", type=str, help="E-mail do usuário.")
        parser.add_argument(
            "--revoke",
            action="store_true",
            help="Remove as permissões is_staff e is_superuser do usuário.",
        )

    def handle(self, *args, **options):
        email = normalize_email_address(options["email"])
        revoke = bool(options["revoke"])

        user = User.objects.filter(email=email).first()
        if user is None:
            raise CommandError(f"Nenhum usuário encontrado com o e-mail '{email}'.")

        user.is_staff = not revoke
        user.is_superuser = not revoke
        user.save(update_fields=["is_staff", "is_superuser", "updated_at"])

        if revoke:
            self.stdout.write(
                self.style.WARNING(f"Permissões de superuser removidas de {email}.")
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(f"Usuário {email} promovido a superuser.")
            )
