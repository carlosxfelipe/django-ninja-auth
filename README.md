# Django Ninja Auth

Template reutilizável de autenticação JWT (`django-ninja-jwt`), recuperação de senha via OTP por e-mail, gestão administrativa via API e painel web administrativo, construído com **Django**, **Django Ninja** e documentação interativa **Scalar**.

<p align="center">
  <img src="preview/scalar.png" alt="Documentação interativa da API no Scalar" width="49%">
  <img src="preview/panel.png" alt="Painel administrativo de usuários" width="49%">
</p>

## Requisitos

- Python `3.14` (conforme `.python-version`)
- [uv](https://docs.astral.sh/uv/)

## Como rodar

1. Clonar o repositório e entrar na pasta:

```bash
git clone https://github.com/carlosxfelipe/django-ninja-auth.git && cd django-ninja-auth
```

2. Instalar dependências e criar o ambiente virtual:

```bash
uv sync
```

3. _(Opcional)_ Criar arquivo `.env` a partir do exemplo:

```bash
cp .env.example .env
```

4. Aplicar as migrações do banco de dados (SQLite):

```bash
uv run python manage.py migrate
```

5. _(Opcional)_ Criar contas de demonstração (`alice@example.com` / `password123` e `bob@example.com` / `password123`):

```bash
uv run python manage.py seed_users
```

## Executar o servidor

```bash
./run.sh
```

O script `run.sh` libera a porta `8000` se ocupada, aplica migrações pendentes, abre `/api/v1/docs` e inicia o servidor em `0.0.0.0:8000` (atendendo navegador local, emuladores e dispositivos na rede).

Para popular usuários de demonstração e superuser (`admin@example.com` / `password123`), rode o script independente:

```bash
./seed.sh
```

Se preferir rodar o servidor manualmente:

```bash
uv run python manage.py runserver 0.0.0.0:8000
```

Para promover ou remover permissões de superuser pelo terminal:

```bash
uv run python manage.py set_superuser email@exemplo.com
uv run python manage.py set_superuser email@exemplo.com --revoke
```

Para rodar os testes automatizados:

```bash
uv run python manage.py test
```

## Rotas disponíveis

### Documentação e Sistema

| Método | Rota                   | Autenticação  | Descrição                               |
| ------ | ---------------------- | ------------- | --------------------------------------- |
| `GET`  | `/api/health`          | Pública       | Health check global (sem versionamento) |
| `GET`  | `/api/v1/docs`         | Pública       | Documentação interativa (Scalar)        |
| `GET`  | `/api/v1/openapi.json` | Pública       | Especificação OpenAPI                   |
| `GET`  | `/api/v1/core/ping`    | Pública       | Endpoint de teste do módulo `core`      |
| `GET`  | `/panel/`              | Sessão Django | Painel web administrativo (Templates)   |
| `GET`  | `/admin/`              | Sessão Django | Painel administrativo do Django         |

### Autenticação e Perfil (`/api/v1/auth`)

| Método  | Rota                           | Autenticação | Descrição                                                                |
| ------- | ------------------------------ | ------------ | ------------------------------------------------------------------------ |
| `POST`  | `/api/v1/auth/register`        | Pública      | Cadastra novo usuário e retorna `{ access, refresh, user }`              |
| `POST`  | `/api/v1/auth/login`           | Pública      | Autentica com `email` e `password` e retorna `{ access, refresh, user }` |
| `POST`  | `/api/v1/auth/forgot-password` | Pública      | Envia código OTP de 6 dígitos por e-mail para recuperação de senha       |
| `POST`  | `/api/v1/auth/reset-password`  | Pública      | Valida código OTP, redefine a senha e revoga sessões JWT                 |
| `POST`  | `/api/v1/auth/refresh`         | Pública      | Renova o `access` token e rotaciona o `refresh` token                    |
| `POST`  | `/api/v1/auth/logout`          | Pública      | Revoga o `refresh` token (blacklist)                                     |
| `GET`   | `/api/v1/auth/me`              | Bearer JWT   | Retorna o perfil do usuário autenticado                                  |
| `PATCH` | `/api/v1/auth/me`              | Bearer JWT   | Atualiza parcialmente o perfil do usuário autenticado                    |

### Tokens JWT padrão (`django-ninja-jwt`)

| Método | Rota                    | Autenticação | Descrição                                                      |
| ------ | ----------------------- | ------------ | -------------------------------------------------------------- |
| `POST` | `/api/v1/token/pair`    | Pública      | Gera par `access` / `refresh` a partir de `email` e `password` |
| `POST` | `/api/v1/token/refresh` | Pública      | Renova o par de tokens usando o `refresh` token                |
| `POST` | `/api/v1/token/verify`  | Pública      | Verifica a validade de um token JWT                            |

### Gestão Administrativa (`/api/v1/admin/users`)

| Método   | Rota                                            | Autenticação       | Descrição                                                         |
| -------- | ----------------------------------------------- | ------------------ | ----------------------------------------------------------------- |
| `GET`    | `/api/v1/admin/users`                           | Bearer JWT (Admin) | Lista usuários com busca (`q`), filtros e paginação               |
| `GET`    | `/api/v1/admin/users/{user_id}`                 | Bearer JWT (Admin) | Detalhes completos do usuário (idade quando informada e sessões)  |
| `PATCH`  | `/api/v1/admin/users/{user_id}`                 | Bearer JWT (Admin) | Atualiza perfil e flags (`is_active`, `is_staff`, `is_superuser`) |
| `POST`   | `/api/v1/admin/users/{user_id}/reset-password`  | Bearer JWT (Admin) | Redefine a senha do usuário (com opção de revogar sessões)        |
| `POST`   | `/api/v1/admin/users/{user_id}/revoke-sessions` | Bearer JWT (Admin) | Coloca os refresh tokens do usuário na blacklist                  |
| `DELETE` | `/api/v1/admin/users/{user_id}`                 | Bearer JWT (Admin) | Exclui o usuário (bloqueia autoexclusão)                          |

## Licença

Este projeto está licenciado sob a [Licença MIT](LICENSE).

Copyright (c) 2026 Carlos Felipe Araújo.
