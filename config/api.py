from types import SimpleNamespace

from accounts.admin_api import router as admin_users_router
from accounts.api import router as accounts_router
from core.api import router as core_router
from ninja_extra import NinjaExtraAPI
from ninja_extra.controllers.base import ControllerBoundRouter
from ninja_jwt.controller import NinjaJWTDefaultController
from scalar_ninja import ScalarConfig, ScalarViewer

# Compatibility shim for django-ninja >= 1.8.0 with django-ninja-extra <= 0.31.7
# where ControllerBoundRouter does not yet expose `.template.webhooks`.
if not hasattr(ControllerBoundRouter, "template"):
    ControllerBoundRouter.template = SimpleNamespace(webhooks={})  # ty: ignore[missing-attribute]

api = NinjaExtraAPI(
    title="Django Ninja Auth API",
    version="1.0.0",
    description="API de autenticação JWT, recuperação via OTP e gestão de usuários com Django Ninja e Scalar",
    docs=ScalarViewer(ScalarConfig(layout="classic")),
)

# JWT endpoints: /api/token/pair, /api/token/refresh, /api/token/verify
api.register_controllers(NinjaJWTDefaultController)


@api.get("/health", tags=["System"])
def health_check(request):
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "django-ninja-auth",
    }


# Register modular routers
api.add_router("/auth", accounts_router)
api.add_router("/admin/users", admin_users_router)
api.add_router("/core", core_router)
