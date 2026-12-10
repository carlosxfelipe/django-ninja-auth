#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

AUTO_YES=0

while [[ $# -gt 0 ]]; do
  case "$1" in
  -y | --yes)
    AUTO_YES=1
    shift
    ;;
  -h | --help)
    echo "Uso: $0 [-y|--yes]"
    echo "  -y, --yes  Executa ambos os seeds (seed_users e seed_superuser) sem perguntar"
    exit 0
    ;;
  *)
    echo "Opção desconhecida: $1" >&2
    exit 1
    ;;
  esac
done

if [[ -x ".venv/bin/python" ]]; then
  PY_RUN=(.venv/bin/python)
elif command -v uv >/dev/null 2>&1; then
  PY_RUN=(uv run python)
else
  echo "❌ Nem '.venv/bin/python' nem 'uv' foram encontrados." >&2
  exit 1
fi

if ! "${PY_RUN[@]}" manage.py migrate --check >/dev/null 2>&1; then
  echo "🗄️  Aplicando migrações pendentes..."
  "${PY_RUN[@]}" manage.py migrate
fi

SEED_STATUS=$("${PY_RUN[@]}" manage.py shell -c "
from accounts.management.commands.seed_superuser import DEFAULT_SUPERUSER_EMAIL
from accounts.management.commands.seed_users import DEMO_ACCOUNTS
from accounts.models import User

demo_emails = [a.email for a in DEMO_ACCOUNTS]
users_done = '1' if User.objects.filter(email__in=demo_emails).count() == len(demo_emails) else '0'
su_done = '1' if User.objects.filter(
    email=DEFAULT_SUPERUSER_EMAIL,
    is_staff=True,
    is_superuser=True,
    is_active=True,
).exists() else '0'
print(f'{users_done}:{su_done}')
" 2>/dev/null | tail -n 1 | tr -d '[:space:]')

IFS=":" read -r SEED_USERS_DONE SEED_SUPERUSER_DONE <<<"${SEED_STATUS:-0:0}"

ask_and_run_seed() {
  local done_flag="$1"
  local command_name="$2"
  local label="$3"

  if [[ "$AUTO_YES" == "1" ]]; then
    "${PY_RUN[@]}" manage.py "$command_name"
    return
  fi

  local status_hint="pendente"
  if [[ "$done_flag" == "1" ]]; then
    status_hint="já aplicado"
  fi

  while true; do
    read -r -p "${label} (${status_hint}) (y/n) [y]: " REPLY || {
      echo "⏭️  Pulando ${command_name}."
      return
    }
    case "$(echo "${REPLY:-y}" | tr '[:upper:]' '[:lower:]')" in
    y | yes | s | sim)
      "${PY_RUN[@]}" manage.py "$command_name"
      return
      ;;
    n | no | nao | não)
      echo "⏭️  Pulando ${command_name}."
      return
      ;;
    *)
      echo "Responda com 'y' ou 'n'."
      ;;
    esac
  done
}

ask_and_run_seed "$SEED_USERS_DONE" "seed_users" "🌱 Rodar seed de usuários demo (seed_users)?"
ask_and_run_seed "$SEED_SUPERUSER_DONE" "seed_superuser" "👑 Rodar seed de superuser (seed_superuser)?"
