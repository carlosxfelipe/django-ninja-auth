#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"

while [[ $# -gt 0 ]]; do
  case "$1" in
  -p | --port)
    if [[ $# -lt 2 ]]; then
      echo "Faltou informar a porta após $1" >&2
      exit 1
    fi
    PORT="$2"
    shift 2
    ;;
  -H | --host)
    if [[ $# -lt 2 ]]; then
      echo "Faltou informar o host após $1" >&2
      exit 1
    fi
    HOST="$2"
    shift 2
    ;;
  -h | --help)
    echo "Uso: $0 [-p|--port PORTA] [-H|--host HOST]"
    echo "  Padrão: HOST=0.0.0.0 PORT=8000"
    exit 0
    ;;
  *)
    if [[ "$1" =~ ^[0-9]+$ ]]; then
      PORT="$1"
      shift
    else
      echo "Opção desconhecida: $1" >&2
      exit 1
    fi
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

# 1. Limpa a porta caso já esteja ocupada
if command -v lsof >/dev/null 2>&1; then
  PIDS=$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)
  if [[ -n "$PIDS" ]]; then
    echo "🧹 Porta ${PORT} ocupada (PID: ${PIDS//$'\n'/, }). Encerrando processo(s)..."
    echo "$PIDS" | xargs kill -TERM 2>/dev/null || true

    for _ in {1..20}; do
      sleep 0.1
      REMAINING=$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)
      if [[ -z "$REMAINING" ]]; then
        break
      fi
    done

    REMAINING=$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)
    if [[ -n "$REMAINING" ]]; then
      echo "⚠️  Forçando encerramento na porta ${PORT} (PID: ${REMAINING//$'\n'/, })..."
      echo "$REMAINING" | xargs kill -KILL 2>/dev/null || true
      sleep 0.2
    fi
  fi
fi

# 2. Aplica migrações pendentes
if ! "${PY_RUN[@]}" manage.py migrate --check >/dev/null 2>&1; then
  echo "🗄️  Aplicando migrações pendentes..."
  "${PY_RUN[@]}" manage.py migrate
fi

# 3. Abre a documentação (/api/v1/docs) assim que o servidor estiver respondendo
BROWSER_HOST="$HOST"
if [[ "$BROWSER_HOST" == "0.0.0.0" || "$BROWSER_HOST" == "::" ]]; then
  BROWSER_HOST="127.0.0.1"
fi
DOCS_URL="http://${BROWSER_HOST}:${PORT}/api/v1/docs"
HEALTH_URL="http://${BROWSER_HOST}:${PORT}/api/health"

OPENER_PID=""
cleanup() {
  if [[ -n "$OPENER_PID" ]] && kill -0 "$OPENER_PID" 2>/dev/null; then
    kill "$OPENER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

(
  for _ in {1..75}; do
    if command -v curl >/dev/null 2>&1 && curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
      break
    fi
    sleep 0.2
  done

  if command -v open >/dev/null 2>&1; then
    open "$DOCS_URL" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$DOCS_URL" >/dev/null 2>&1 || true
  fi
) &
OPENER_PID=$!

echo "🚀 Iniciando servidor em http://${HOST}:${PORT} (docs: ${DOCS_URL})..."
"${PY_RUN[@]}" manage.py runserver "${HOST}:${PORT}"
