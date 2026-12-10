import json
import re
from datetime import date, timedelta

from accounts.admin import UserAdmin
from accounts.forms import CustomUserChangeForm, CustomUserCreationForm
from accounts.models import PasswordResetOTP, User
from django.contrib import admin as django_admin
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone


def _birth_date_for_age(years: int) -> str:
    today = timezone.localdate()
    try:
        return today.replace(year=today.year - years).isoformat()
    except ValueError:
        # Handle Feb 29 on leap years
        return today.replace(year=today.year - years, day=28).isoformat()


class AuthApiTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.valid_register_payload = {
            "email": "  Maria.Clara@Example.COM ",
            "password": "password123",
            "name": "  Maria Clara  ",
            "birth_date": "1995-04-12",
        }

    def _post_json(self, url: str, data: dict, token: str | None = None):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        return self.client.post(
            url,
            data=json.dumps(data),
            content_type="application/json",
            headers=headers,
        )

    def _patch_json(self, url: str, data: dict, token: str | None = None):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        return self.client.patch(
            url,
            data=json.dumps(data),
            content_type="application/json",
            headers=headers,
        )

    def test_register_success_creates_user_and_returns_tokens(self):
        res = self._post_json("/api/v1/auth/register", self.valid_register_payload)
        self.assertEqual(res.status_code, 201)

        body = res.json()
        self.assertIn("access", body)
        self.assertIn("refresh", body)
        user_data = body["user"]
        self.assertEqual(user_data["email"], "maria.clara@example.com")
        self.assertEqual(user_data["name"], "Maria Clara")
        self.assertEqual(user_data["birth_date"], "1995-04-12")
        self.assertTrue(User.objects.filter(email="maria.clara@example.com").exists())

    def test_register_without_birth_date_succeeds(self):
        res = self._post_json(
            "/api/v1/auth/register",
            {
                "email": "semdata@example.com",
                "password": "password123",
                "name": "Sem Data",
            },
        )
        self.assertEqual(res.status_code, 201)
        self.assertIsNone(res.json()["user"]["birth_date"])

    def test_register_duplicate_email_returns_409(self):
        first = self._post_json("/api/v1/auth/register", self.valid_register_payload)
        self.assertEqual(first.status_code, 201)

        duplicate_payload = {
            **self.valid_register_payload,
            "email": "MARIA.CLARA@example.com",
        }
        second = self._post_json("/api/v1/auth/register", duplicate_payload)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json()["code"], "EMAIL_IN_USE")

    def test_register_validates_profile_rules(self):
        invalid_cases = [
            {**self.valid_register_payload, "email": "not-an-email"},
            {**self.valid_register_payload, "password": "12345"},
            {**self.valid_register_payload, "password": "      "},
            {**self.valid_register_payload, "name": " A "},
            {**self.valid_register_payload, "birth_date": _birth_date_for_age(13)},
            {
                **self.valid_register_payload,
                "birth_date": (date.today() + timedelta(days=1)).isoformat(),
            },
            {**self.valid_register_payload, "birth_date": _birth_date_for_age(101)},
        ]

        for payload in invalid_cases:
            res = self._post_json("/api/v1/auth/register", payload)
            self.assertEqual(res.status_code, 422, f"Expected 422 for {payload}")

    def test_register_accepts_minimum_valid_age_14(self):
        payload = {
            **self.valid_register_payload,
            "email": "teen@example.com",
            "birth_date": _birth_date_for_age(14),
        }
        res = self._post_json("/api/v1/auth/register", payload)
        self.assertEqual(res.status_code, 201)

    def test_register_accepts_maximum_valid_age_100(self):
        payload = {
            **self.valid_register_payload,
            "email": "centenarian@example.com",
            "birth_date": _birth_date_for_age(100),
        }
        res = self._post_json("/api/v1/auth/register", payload)
        self.assertEqual(res.status_code, 201)

    def test_login_success_case_insensitive_and_trimmed(self):
        self._post_json("/api/v1/auth/register", self.valid_register_payload)

        res = self._post_json(
            "/api/v1/auth/login",
            {"email": " MARIA.CLARA@Example.com ", "password": "password123"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("access", body)
        self.assertIn("refresh", body)
        self.assertEqual(body["user"]["email"], "maria.clara@example.com")

    def test_login_invalid_credentials_and_inactive_user(self):
        self._post_json("/api/v1/auth/register", self.valid_register_payload)

        wrong_pw = self._post_json(
            "/api/v1/auth/login",
            {"email": "maria.clara@example.com", "password": "wrong-password"},
        )
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertEqual(wrong_pw.json()["code"], "INVALID_CREDENTIALS")

        unknown = self._post_json(
            "/api/v1/auth/login",
            {"email": "nobody@example.com", "password": "password123"},
        )
        self.assertEqual(unknown.status_code, 401)
        self.assertEqual(unknown.json()["code"], "INVALID_CREDENTIALS")

        User.objects.filter(email="maria.clara@example.com").update(is_active=False)
        inactive = self._post_json(
            "/api/v1/auth/login",
            {"email": "maria.clara@example.com", "password": "password123"},
        )
        self.assertEqual(inactive.status_code, 401)

    def test_ninja_jwt_token_pair_works_with_email(self):
        self._post_json("/api/v1/auth/register", self.valid_register_payload)
        res = self._post_json(
            "/api/v1/token/pair",
            {"email": "MARIA.CLARA@example.com", "password": "password123"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.json())
        self.assertIn("refresh", res.json())

    def test_me_requires_auth_and_allows_partial_profile_update(self):
        unauth = self.client.get("/api/v1/auth/me")
        self.assertEqual(unauth.status_code, 401)

        reg = self._post_json(
            "/api/v1/auth/register",
            {
                **self.valid_register_payload,
                "email": "carlos@example.com",
                "name": "Carlos",
            },
        )
        access = reg.json()["access"]

        me_res = self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}
        )
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["name"], "Carlos")

        patch_res = self._patch_json(
            "/api/v1/auth/me",
            {
                "name": "  Carlos Felipe  ",
                "birth_date": "1990-01-15",
            },
            token=access,
        )
        self.assertEqual(patch_res.status_code, 200)
        updated = patch_res.json()
        self.assertEqual(updated["name"], "Carlos Felipe")
        self.assertEqual(updated["birth_date"], "1990-01-15")

        clear_birth_date = self._patch_json(
            "/api/v1/auth/me",
            {"birth_date": None},
            token=access,
        )
        self.assertEqual(clear_birth_date.status_code, 200)
        self.assertIsNone(clear_birth_date.json()["birth_date"])

        null_patch = self._patch_json(
            "/api/v1/auth/me",
            {"name": None},
            token=access,
        )
        self.assertEqual(null_patch.status_code, 422)

    def test_refresh_rotates_and_logout_blacklists_token(self):
        reg = self._post_json("/api/v1/auth/register", self.valid_register_payload)
        refresh_1 = reg.json()["refresh"]

        ref_res = self._post_json("/api/v1/auth/refresh", {"refresh": refresh_1})
        self.assertEqual(ref_res.status_code, 200)
        refresh_2 = ref_res.json()["refresh"]
        self.assertNotEqual(refresh_1, refresh_2)

        # Old refresh token must be blacklisted after rotation
        reused_res = self._post_json("/api/v1/auth/refresh", {"refresh": refresh_1})
        self.assertEqual(reused_res.status_code, 401)
        self.assertEqual(reused_res.json()["code"], "INVALID_TOKEN")

        # Logout blacklists refresh_2
        logout_res = self._post_json("/api/v1/auth/logout", {"refresh": refresh_2})
        self.assertEqual(logout_res.status_code, 200)

        after_logout = self._post_json("/api/v1/auth/refresh", {"refresh": refresh_2})
        self.assertEqual(after_logout.status_code, 401)

    def test_forgot_and_reset_password_otp_flow(self):
        reg = self._post_json("/api/v1/auth/register", self.valid_register_payload)
        self.assertEqual(reg.status_code, 201)
        old_refresh = reg.json()["refresh"]

        # Unknown email still returns 200 without sending email
        unknown_res = self._post_json(
            "/api/v1/auth/forgot-password",
            {"email": "naoexiste@example.com"},
        )
        self.assertEqual(unknown_res.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

        # Request first OTP, then supersede it with a second request
        first_req = self._post_json(
            "/api/v1/auth/forgot-password",
            {"email": "  MARIA.CLARA@example.com "},
        )
        self.assertEqual(first_req.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        first_match = re.search(r"\b(\d{6})\b", str(mail.outbox[0].body))
        self.assertIsNotNone(first_match)
        assert first_match is not None
        first_code = first_match.group(1)

        second_req = self._post_json(
            "/api/v1/auth/forgot-password",
            {"email": "maria.clara@example.com"},
        )
        self.assertEqual(second_req.status_code, 200)
        self.assertEqual(len(mail.outbox), 2)
        second_match = re.search(r"\b(\d{6})\b", str(mail.outbox[1].body))
        self.assertIsNotNone(second_match)
        assert second_match is not None
        second_code = second_match.group(1)

        # Previous OTP was invalidated when the new one was generated
        superseded_res = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": first_code,
                "new_password": "novaSenha123",
            },
        )
        if first_code != second_code:
            self.assertEqual(superseded_res.status_code, 400)
            self.assertEqual(superseded_res.json()["code"], "INVALID_OTP")
        else:
            # Re-issue a fresh code if both random 6-digit codes collided
            self._post_json(
                "/api/v1/auth/forgot-password",
                {"email": "maria.clara@example.com"},
            )
            match = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
            assert match is not None
            second_code = match.group(1)

        # Invalid format returns 422
        bad_format = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": "12ab",
                "new_password": "novaSenha123",
            },
        )
        self.assertEqual(bad_format.status_code, 422)

        # Wrong code fails with 400 INVALID_OTP
        wrong_code = "000000" if second_code != "000000" else "999999"
        wrong_res = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": wrong_code,
                "new_password": "novaSenha123",
            },
        )
        self.assertEqual(wrong_res.status_code, 400)
        self.assertEqual(wrong_res.json()["code"], "INVALID_OTP")

        # Valid code updates password, revokes old refresh token, and is single-use
        reset_res = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": second_code,
                "new_password": "novaSenha123",
            },
        )
        self.assertEqual(reset_res.status_code, 200)

        reused_otp = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": second_code,
                "new_password": "outraSenha123",
            },
        )
        self.assertEqual(reused_otp.status_code, 400)

        old_refresh_res = self._post_json(
            "/api/v1/auth/refresh",
            {"refresh": old_refresh},
        )
        self.assertEqual(old_refresh_res.status_code, 401)

        old_login = self._post_json(
            "/api/v1/auth/login",
            {"email": "maria.clara@example.com", "password": "password123"},
        )
        self.assertEqual(old_login.status_code, 401)

        new_login = self._post_json(
            "/api/v1/auth/login",
            {"email": "maria.clara@example.com", "password": "novaSenha123"},
        )
        self.assertEqual(new_login.status_code, 200)

    def test_otp_locks_after_max_attempts_and_rejects_expired(self):
        self._post_json("/api/v1/auth/register", self.valid_register_payload)
        self._post_json(
            "/api/v1/auth/forgot-password",
            {"email": "maria.clara@example.com"},
        )
        match = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
        assert match is not None
        real_code = match.group(1)
        wrong_code = "000000" if real_code != "000000" else "999999"

        for _ in range(5):
            attempt = self._post_json(
                "/api/v1/auth/reset-password",
                {
                    "email": "maria.clara@example.com",
                    "code": wrong_code,
                    "new_password": "novaSenha123",
                },
            )
            self.assertEqual(attempt.status_code, 400)

        # Even the real code must now be rejected because max attempts were reached
        locked_attempt = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": real_code,
                "new_password": "novaSenha123",
            },
        )
        self.assertEqual(locked_attempt.status_code, 400)

        # Request a fresh OTP and force expiration
        self._post_json(
            "/api/v1/auth/forgot-password",
            {"email": "maria.clara@example.com"},
        )
        match_2 = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
        assert match_2 is not None
        expired_code = match_2.group(1)
        PasswordResetOTP.objects.filter(used_at__isnull=True).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        expired_res = self._post_json(
            "/api/v1/auth/reset-password",
            {
                "email": "maria.clara@example.com",
                "code": expired_code,
                "new_password": "novaSenha123",
            },
        )
        self.assertEqual(expired_res.status_code, 400)

    def test_openapi_schema_and_seed_users_command(self):
        health_res = self.client.get("/api/health")
        self.assertEqual(health_res.status_code, 200)
        self.assertEqual(
            health_res.json(),
            {"status": "healthy", "service": "django-ninja-auth"},
        )
        self.assertEqual(self.client.get("/api/v1/health").status_code, 404)

        docs_res = self.client.get("/api/v1/docs")
        self.assertEqual(docs_res.status_code, 200)
        self.assertContains(docs_res, "/api/v1/openapi.json")

        schema_res = self.client.get("/api/v1/openapi.json")
        self.assertEqual(schema_res.status_code, 200)
        paths = schema_res.json()["paths"]
        for expected_path in (
            "/api/v1/auth/register",
            "/api/v1/auth/login",
            "/api/v1/auth/forgot-password",
            "/api/v1/auth/reset-password",
            "/api/v1/auth/refresh",
            "/api/v1/auth/logout",
            "/api/v1/auth/me",
            "/api/v1/admin/users",
            "/api/v1/admin/users/{user_id}",
            "/api/v1/admin/users/{user_id}/reset-password",
            "/api/v1/admin/users/{user_id}/revoke-sessions",
        ):
            self.assertIn(expected_path, paths)

        call_command("seed_users")
        call_command("seed_users")
        self.assertEqual(User.objects.count(), 2)

        alice_login = self._post_json(
            "/api/v1/auth/login",
            {"email": "alice@example.com", "password": "password123"},
        )
        self.assertEqual(alice_login.status_code, 200)
        self.assertEqual(alice_login.json()["user"]["name"], "Alice Silva")

        bob_login = self._post_json(
            "/api/v1/auth/login",
            {"email": "bob@example.com", "password": "password123"},
        )
        self.assertEqual(bob_login.status_code, 200)
        self.assertIsNone(bob_login.json()["user"]["birth_date"])


class AdminManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            email="admin@example.com",
            password="adminpassword123",
            name="Admin Principal",
            birth_date=date(1987, 10, 3),
        )
        self.regular_user = User.objects.create_user(
            email="user@example.com",
            password="userpassword123",
            name="Usuária Teste",
            birth_date=date(1995, 5, 10),
        )

    def _login(self, email: str, password: str) -> dict:
        res = self.client.post(
            "/api/v1/auth/login",
            data=json.dumps({"email": email, "password": password}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_admin_endpoints_require_staff_or_superuser(self):
        unauth = self.client.get("/api/v1/admin/users")
        self.assertEqual(unauth.status_code, 401)

        regular_session = self._login("user@example.com", "userpassword123")
        forbidden = self.client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {regular_session['access']}"},
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_admin_can_list_filter_update_reset_password_revoke_and_delete(self):
        admin_session = self._login("admin@example.com", "adminpassword123")
        admin_headers = {"Authorization": f"Bearer {admin_session['access']}"}

        # Regular user logs in so they have an active refresh token
        regular_session = self._login("user@example.com", "userpassword123")
        regular_refresh = regular_session["refresh"]

        # List & search
        list_res = self.client.get("/api/v1/admin/users?q=user", headers=admin_headers)
        self.assertEqual(list_res.status_code, 200)
        list_body = list_res.json()
        self.assertEqual(list_body["total"], 1)
        item = list_body["items"][0]
        self.assertEqual(item["email"], "user@example.com")
        self.assertEqual(item["active_sessions"], 1)
        self.assertIsNotNone(item["age"])

        # Detail
        detail_res = self.client.get(
            f"/api/v1/admin/users/{self.regular_user.id}", headers=admin_headers
        )
        self.assertEqual(detail_res.status_code, 200)

        # Prevent self-demotion
        self_demote = self.client.patch(
            f"/api/v1/admin/users/{self.admin_user.id}",
            data=json.dumps({"is_superuser": False}),
            content_type="application/json",
            headers=admin_headers,
        )
        self.assertEqual(self_demote.status_code, 400)
        self.assertEqual(self_demote.json()["code"], "SELF_MODIFICATION_NOT_ALLOWED")

        # Revoke sessions
        revoke_res = self.client.post(
            f"/api/v1/admin/users/{self.regular_user.id}/revoke-sessions",
            headers=admin_headers,
        )
        self.assertEqual(revoke_res.status_code, 200)
        self.assertEqual(revoke_res.json()["revoked_count"], 1)

        # Revoked refresh token must now fail
        refresh_attempt = self.client.post(
            "/api/v1/auth/refresh",
            data=json.dumps({"refresh": regular_refresh}),
            content_type="application/json",
        )
        self.assertEqual(refresh_attempt.status_code, 401)

        # Reset password + login with new password
        reset_res = self.client.post(
            f"/api/v1/admin/users/{self.regular_user.id}/reset-password",
            data=json.dumps(
                {"new_password": "newpassword456", "revoke_sessions": True}
            ),
            content_type="application/json",
            headers=admin_headers,
        )
        self.assertEqual(reset_res.status_code, 200)
        self._login("user@example.com", "newpassword456")

        # Deactivate user via PATCH revokes new session
        deactivate_res = self.client.patch(
            f"/api/v1/admin/users/{self.regular_user.id}",
            data=json.dumps({"is_active": False}),
            content_type="application/json",
            headers=admin_headers,
        )
        self.assertEqual(deactivate_res.status_code, 200)
        self.assertFalse(deactivate_res.json()["is_active"])
        self.assertEqual(deactivate_res.json()["active_sessions"], 0)

        # Prevent self-delete
        self_delete = self.client.delete(
            f"/api/v1/admin/users/{self.admin_user.id}", headers=admin_headers
        )
        self.assertEqual(self_delete.status_code, 400)
        self.assertEqual(self_delete.json()["code"], "SELF_DELETE_NOT_ALLOWED")

        # Delete regular user
        delete_res = self.client.delete(
            f"/api/v1/admin/users/{self.regular_user.id}", headers=admin_headers
        )
        self.assertEqual(delete_res.status_code, 200)
        self.assertFalse(User.objects.filter(pk=self.regular_user.id).exists())

    def test_django_user_admin_forms_and_actions(self):
        ua = UserAdmin(User, django_admin.site)
        self.assertIs(ua.add_form, CustomUserCreationForm)
        self.assertIs(ua.form, CustomUserChangeForm)

        creation_form = CustomUserCreationForm(
            data={
                "email": "  NovoAdmin@Example.com ",
                "name": "Novo Usuário",
                "birth_date": "1992-07-15",
                "password1": "strongpass123",
                "password2": "strongpass123",
            }
        )
        self.assertTrue(creation_form.is_valid(), creation_form.errors)
        created_user = creation_form.save()
        self.assertEqual(created_user.email, "novoadmin@example.com")

        # Test admin actions via real Django Admin changelist endpoint
        self._login("user@example.com", "userpassword123")
        self.client.force_login(self.admin_user)

        deactivate_action = self.client.post(
            "/admin/accounts/user/",
            data={
                "action": "deactivate_users",
                "_selected_action": [
                    str(self.admin_user.pk),
                    str(self.regular_user.pk),
                ],
            },
        )
        self.assertEqual(deactivate_action.status_code, 302)
        self.admin_user.refresh_from_db()
        self.regular_user.refresh_from_db()
        self.assertTrue(self.admin_user.is_active)
        self.assertFalse(self.regular_user.is_active)

        csv_response = self.client.post(
            "/admin/accounts/user/",
            data={
                "action": "export_users_csv",
                "_selected_action": [
                    str(self.admin_user.pk),
                    str(self.regular_user.pk),
                ],
            },
        )
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn("admin@example.com", csv_response.content.decode("utf-8"))

    def test_set_superuser_management_command(self):
        call_command("set_superuser", "USER@example.com")
        self.regular_user.refresh_from_db()
        self.assertTrue(self.regular_user.is_staff)
        self.assertTrue(self.regular_user.is_superuser)

        call_command("set_superuser", "user@example.com", "--revoke")
        self.regular_user.refresh_from_db()
        self.assertFalse(self.regular_user.is_staff)
        self.assertFalse(self.regular_user.is_superuser)

        with self.assertRaises(CommandError):
            call_command("set_superuser", "missing@example.com")

    def test_seed_superuser_management_command(self):
        self.admin_user.delete()
        call_command("seed_superuser")
        call_command("seed_superuser")

        su = User.objects.get(email="admin@example.com")
        self.assertTrue(su.is_staff)
        self.assertTrue(su.is_superuser)
        self.assertTrue(su.is_active)
        self.assertTrue(su.check_password("password123"))


class PanelManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            email="admin@example.com",
            password="adminpassword123",
            name="Admin Painel",
            birth_date=date(1987, 10, 3),
        )
        self.regular_user = User.objects.create_user(
            email="user@example.com",
            password="userpassword123",
            name="Usuária Painel",
            birth_date=None,
        )

    def _api_login(self, email: str, password: str) -> dict:
        res = self.client.post(
            "/api/v1/auth/login",
            data=json.dumps({"email": email, "password": password}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        return res.json()

    def test_panel_requires_staff_session(self):
        anon = self.client.get("/panel/users/")
        self.assertEqual(anon.status_code, 302)
        self.assertIn("/panel/login/", anon["Location"])

        self.client.force_login(self.regular_user)
        forbidden = self.client.get("/panel/users/")
        self.assertEqual(forbidden.status_code, 403)
        self.assertContains(forbidden, "Acesso restrito", status_code=403)

    def test_panel_login_list_create_edit_sessions_reset_and_delete(self):
        login_res = self.client.post(
            "/panel/login/",
            data={"username": "admin@example.com", "password": "adminpassword123"},
        )
        self.assertEqual(login_res.status_code, 302)
        self.assertEqual(login_res["Location"], "/panel/users/")

        # Regular user opens an API session
        api_session = self._api_login("user@example.com", "userpassword123")
        refresh_token = api_session["refresh"]

        # List and search
        list_res = self.client.get("/panel/users/?q=user&is_active=true")
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, "1 usuário(s) encontrado(s)")
        self.assertContains(list_res, "user@example.com")
        self.assertNotContains(list_res, "Admin Painel")

        # Create user via /panel/users/new/
        create_res = self.client.post(
            "/panel/users/new/",
            data={
                "email": "novo@example.com",
                "name": "Novo Usuário",
                "birth_date": "1994-06-15",
                "password1": "strongpass123",
                "password2": "strongpass123",
            },
        )
        self.assertEqual(create_res.status_code, 302)
        created = User.objects.get(email="novo@example.com")
        self.assertEqual(create_res["Location"], f"/panel/users/{created.id}/")

        # Detail view shows active JWT session and handles optional birth_date
        detail_res = self.client.get(f"/panel/users/{self.regular_user.id}/")
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, "Usuária Painel")

        # Block self-demotion
        self_edit = self.client.post(
            f"/panel/users/{self.admin_user.id}/",
            data={
                "name": "Admin Painel",
                "birth_date": "1987-10-03",
                "is_active": "on",
                "is_staff": "on",
            },
        )
        self.assertEqual(self_edit.status_code, 302)
        self.admin_user.refresh_from_db()
        self.assertTrue(self.admin_user.is_superuser)

        # Revoke sessions from panel
        revoke_res = self.client.post(
            f"/panel/users/{self.regular_user.id}/revoke-sessions/"
        )
        self.assertEqual(revoke_res.status_code, 302)

        refresh_attempt = self.client.post(
            "/api/v1/auth/refresh",
            data=json.dumps({"refresh": refresh_token}),
            content_type="application/json",
        )
        self.assertEqual(refresh_attempt.status_code, 401)

        # Reset password from panel
        reset_res = self.client.post(
            f"/panel/users/{self.regular_user.id}/reset-password/",
            data={"new_password": "newpanelpass456", "revoke_sessions": "on"},
        )
        self.assertEqual(reset_res.status_code, 302)
        self._api_login("user@example.com", "newpanelpass456")

        # Deactivate user via panel form revokes active session
        deactivate_res = self.client.post(
            f"/panel/users/{self.regular_user.id}/",
            data={
                "name": "Usuária Atualizada",
                "birth_date": "1995-05-10",
            },
        )
        self.assertEqual(deactivate_res.status_code, 302)
        self.regular_user.refresh_from_db()
        self.assertFalse(self.regular_user.is_active)
        self.assertEqual(self.regular_user.name, "Usuária Atualizada")

        # Prevent self-delete and allow deleting created user
        self_delete = self.client.post(f"/panel/users/{self.admin_user.id}/delete/")
        self.assertEqual(self_delete.status_code, 302)
        self.assertTrue(User.objects.filter(pk=self.admin_user.id).exists())

        delete_res = self.client.post(f"/panel/users/{created.id}/delete/")
        self.assertEqual(delete_res.status_code, 302)
        self.assertEqual(delete_res["Location"], "/panel/users/")
        self.assertFalse(User.objects.filter(pk=created.id).exists())

    def test_panel_send_otp_shows_dev_code_only_in_debug_and_lists_history(self):
        self.client.force_login(self.admin_user)

        with override_settings(DEBUG=True):
            send_debug = self.client.post(
                f"/panel/users/{self.regular_user.id}/send-otp/",
                follow=True,
            )
        self.assertEqual(send_debug.status_code, 200)
        match = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
        assert match is not None
        debug_code = match.group(1)
        self.assertContains(send_debug, f"(dev: {debug_code})")
        self.assertContains(send_debug, "Códigos de recuperação (OTP)")
        self.assertContains(send_debug, "Ativo")

        with override_settings(DEBUG=False):
            send_prod = self.client.post(
                f"/panel/users/{self.regular_user.id}/send-otp/",
                follow=True,
            )
        self.assertEqual(send_prod.status_code, 200)
        match_prod = re.search(r"\b(\d{6})\b", str(mail.outbox[-1].body))
        assert match_prod is not None
        prod_code = match_prod.group(1)
        self.assertNotContains(send_prod, f"(dev: {prod_code})")
        self.assertContains(
            send_prod,
            f"Código OTP enviado para {self.regular_user.email}.",
        )
        self.assertContains(send_prod, "Usado")
