# Django Ninja Auth — Agent Guidelines

This is a reusable Django + Django Ninja JWT authentication & user administration API template managed with `uv` and Python 3.14.

## Mandatory Verification Before Finishing Any Task

Always run the full verification suite after making Python, configuration, or template changes (use `uv run ...`, or `.venv/bin/...` directly when running in an environment where `uv` is unavailable):

```bash
uv run ty check
uv run ruff check .
uv run ruff format --check apps config
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py test
```

### Why `ty check` is mandatory

- The project uses **ty** (`ty` is installed in `[dependency-groups] dev` in `pyproject.toml`) alongside `django-stubs` and `ruff` in the Astral toolchain.
- Because `ty` does not execute the mypy Django plugin, `ruff` alone will **not** catch `django-stubs` or Django Ninja typing mismatches (for example: using `QueryEx` + `P(...)` instead of calling `Query(...)`, narrowing `request.user` with `isinstance(..., User)`, passing `headers={...}` instead of `**headers` to `django.test.Client`, or keeping model overrides compatible with `AbstractBaseUser`).
- Never declare a task complete until `ty check` reports **0 errors** (and resolve any warnings it flags).

## Project Structure & Conventions

- **Modular apps:** Django apps live under `apps/` (added to `sys.path` in `config/settings.py` and configured in `pyproject.toml` under `[tool.ty.environment] extra-paths = ["apps"]`).
- **International code, localized copy (`pt-BR`):**
  - Keep all code, module names, URLs, model/schema fields, functions, variables, and CSS classes in **English**.
  - Keep user-facing UI copy (template text, form labels, validation errors, API error messages) in **Brazilian Portuguese (`pt-BR`)**.
- **Formatting & templates:**
  - `./fmt.sh` formats Python (`ruff`), non-template web/Markdown files (`prettier`), and shell scripts (`shfmt`).
  - Never run Prettier on Django HTML templates (`**/templates/**/*.html` is ignored in `.prettierignore` and skipped by `fmt.sh`).
- **Database & scripts:**
  - `./run.sh` clears port `8000`, applies pending migrations, opens `/api/v1/docs`, and runs `manage.py runserver 0.0.0.0:8000`.
  - `./seed.sh` runs independently to apply migrations and interactively prompt for `seed_users` and `seed_superuser`.
