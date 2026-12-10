from dataclasses import dataclass
from datetime import date

from accounts.models import User
from django.core.management.base import BaseCommand


@dataclass(frozen=True, slots=True)
class DemoAccount:
    email: str
    password: str
    name: str
    birth_date: date | None


DEMO_ACCOUNTS: tuple[DemoAccount, ...] = (
    DemoAccount(
        email="alice@example.com",
        password="password123",
        name="Alice Silva",
        birth_date=date(1995, 4, 12),
    ),
    DemoAccount(
        email="bob@example.com",
        password="password123",
        name="Bruno Costa",
        birth_date=None,
    ),
)


class Command(BaseCommand):
    help = "Cria contas de demonstração para desenvolvimento e testes manuais."

    def handle(self, *args, **options):
        created_count = 0
        for account in DEMO_ACCOUNTS:
            if User.objects.filter(email=account.email).exists():
                self.stdout.write(f"Já existe: {account.email}")
                continue

            User.objects.create_user(
                email=account.email,
                password=account.password,
                name=account.name,
                birth_date=account.birth_date,
            )
            created_count += 1
            self.stdout.write(self.style.SUCCESS(f"Criado: {account.email}"))

        self.stdout.write(
            self.style.SUCCESS(f"Concluído. {created_count} usuário(s) criado(s).")
        )
