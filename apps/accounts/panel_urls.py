from accounts import panel_views
from django.contrib.auth.views import LogoutView
from django.urls import path

app_name = "panel"

urlpatterns = [
    path("", panel_views.panel_index, name="index"),
    path("login/", panel_views.PanelLoginView.as_view(), name="login"),
    path(
        "logout/",
        LogoutView.as_view(next_page="panel:login"),
        name="logout",
    ),
    path("users/", panel_views.user_list, name="user_list"),
    path("users/new/", panel_views.user_create, name="user_create"),
    path("users/<uuid:user_id>/", panel_views.user_detail, name="user_detail"),
    path(
        "users/<uuid:user_id>/reset-password/",
        panel_views.user_reset_password,
        name="user_reset_password",
    ),
    path(
        "users/<uuid:user_id>/revoke-sessions/",
        panel_views.user_revoke_sessions,
        name="user_revoke_sessions",
    ),
    path(
        "users/<uuid:user_id>/send-otp/",
        panel_views.user_send_otp,
        name="user_send_otp",
    ),
    path(
        "users/<uuid:user_id>/delete/",
        panel_views.user_delete,
        name="user_delete",
    ),
]
