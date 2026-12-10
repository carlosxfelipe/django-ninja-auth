#!/usr/bin/env bash
set -e

# 1. Formata código Python (prefere ruff, com fallback para uvx ruff)
if command -v ruff >/dev/null 2>&1; then
  echo "🐍 Formatando código Python (ruff)..."
  find . -name "*.py" -not -path "*/.*" -not -path "*/.venv/*" -exec ruff format {} +
elif command -v uvx >/dev/null 2>&1; then
  echo "🐍 Formatando código Python (uvx ruff)..."
  find . -name "*.py" -not -path "*/.*" -not -path "*/.venv/*" -exec uvx ruff format {} +
else
  echo "⚠️  Nem 'ruff' nem 'uvx' encontrados. Pulando formatação Python."
fi

# 2. Formata arquivos web e Markdown com Prettier (.js, .css, .html, .md; ignora templates Django)
if command -v prettier >/dev/null 2>&1; then
  echo "✨ Formatando arquivos (.js, .css, .html, .md com prettier)..."
  find . \( -name "*.js" -o -name "*.css" -o -name "*.html" -o -name "*.md" \) -not -path "*/.*" -not -path "*/node_modules/*" -not -path "*/templates/*" -exec prettier --write {} +
elif command -v npx >/dev/null 2>&1; then
  echo "✨ Formatando arquivos (.js, .css, .html, .md com npx prettier)..."
  find . \( -name "*.js" -o -name "*.css" -o -name "*.html" -o -name "*.md" \) -not -path "*/.*" -not -path "*/node_modules/*" -not -path "*/templates/*" -exec npx --yes prettier --write {} +
else
  echo "⚠️  Nem 'prettier' nem 'npx' encontrados. Pulando formatação com Prettier."
fi

# 3. Formata scripts shell (prefere shfmt do brew, com fallback para uvx)
if command -v shfmt >/dev/null 2>&1; then
  echo "📜 Formatando scripts shell (shfmt)..."
  find . -name "*.sh" -not -path "*/.*" -exec shfmt -i 2 -w {} +
elif command -v uvx >/dev/null 2>&1; then
  echo "📜 Formatando scripts shell (uvx shfmt-py)..."
  find . -name "*.sh" -not -path "*/.*" -exec uvx --from shfmt-py shfmt -i 2 -w {} +
else
  echo "⚠️  Nem 'shfmt' nem 'uvx' encontrados. Instale com: brew install shfmt"
fi

echo "✅ Concluído!"
