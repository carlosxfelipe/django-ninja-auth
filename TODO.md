# Pendências — Django Ninja Auth

## E-mail em produção (Recuperação de senha OTP)

- [ ] Configurar `MAILERS["default"]` em `config/settings.py` para disparo real de e-mails (ex.: `django.core.mail.backends.smtp.EmailBackend` com `HOST`, `PORT`, `USER`, `PASSWORD` e `USE_TLS`, ou provedor transacional como Resend, Amazon SES ou Postmark).
  - _Nota:_ em Django 6.1 não é permitido definir `EMAIL_BACKEND` junto com `MAILERS`. Em desenvolvimento, o padrão atual continua sendo `django.core.mail.backends.console.EmailBackend` (imprime o OTP de 6 dígitos no terminal).
- [ ] Definir `DEFAULT_FROM_EMAIL` com um endereço/domínio válido em produção.

## Cadastro de usuário

- [ ] (Opcional) Implementar validação de e-mail por OTP no cadastro (`POST /api/v1/auth/register`) antes de ativar/verificar a conta, reutilizando a infraestrutura de recuperação de senha.
