import contextvars
from collections.abc import Callable

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .api_client import DuoClient, GeneratedClient
from .config import Settings

# Per-request credential isolation via contextvars.
# GatewayTokenMiddleware sets this before the MCP handler runs.
# Python asyncio copies context per task, so concurrent SSE connections are isolated.
_gateway_creds_var: contextvars.ContextVar[tuple[str, str, str] | None] = contextvars.ContextVar(
    "duo_gateway_creds", default=None
)


def get_client_from_context() -> DuoClient | None:
    """Resolve the active DuoClient for the current request context."""
    creds = _gateway_creds_var.get()
    if not creds:
        return None
    ikey, skey, host = creds
    return DuoClient(ikey, skey, host)


class GatewayTokenMiddleware:
    """ASGI middleware.

    Reads X-Duo-Ikey, X-Duo-Skey, and X-Duo-Api-Host (all required) from
    request headers and stores them in the contextvar. Returns 401 if any is
    missing on /mcp requests.
    """

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not path.startswith("/mcp"):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        ikey = request.headers.get("x-duo-ikey")
        skey = request.headers.get("x-duo-skey")
        api_host = request.headers.get("x-duo-api-host")
        if not ikey or not skey or not api_host:
            response = JSONResponse(
                {
                    "error": "Missing credentials",
                    "message": (
                        "This server requires the X-Duo-Ikey, X-Duo-Skey, and "
                        "X-Duo-Api-Host headers"
                    ),
                    "required_headers": ["X-Duo-Ikey", "X-Duo-Skey", "X-Duo-Api-Host"],
                    "optional_headers": [],
                },
                status_code=401,
            )
            await response(scope, receive, send)
            return

        ctx_token = _gateway_creds_var.set((ikey, skey, api_host))
        try:
            await self.app(scope, receive, send)
        finally:
            _gateway_creds_var.reset(ctx_token)


def create_mcp_server(settings: Settings, check_grant=None) -> FastMCP:
    """Build the FastMCP server instance and register all Duo tools."""
    # DNS-rebinding protection is a browser-oriented safeguard that rejects
    # non-localhost Host headers with 421. Disable it so the server works
    # correctly behind a reverse proxy or docker network.
    mcp = FastMCP(
        name="duo-mcp",
        instructions=(
            "Cisco Duo is a multi-factor authentication (MFA) and zero-trust "
            "access platform. This server exposes Duo's Admin API for MFA "
            "synchronization, user pre-enrollment, and enrollment-push "
            "verification against a customer's Duo account.\n\n"
            "Core resources: users (duo_users_*) and the authentication "
            "factors a user can hold — phones (duo_phones_*), hardware "
            "tokens (duo_tokens_*), WebAuthn/security-key credentials "
            "(duo_webauthn_credentials_*) — plus groups (duo_groups_*) used "
            "to organize users.\n\n"
            "Typical flows:\n"
            "- MFA sync: duo_users_retrieve_users / "
            "duo_users_retrieve_user_by_id to check current state, then "
            "duo_users_synchronize_user_from_directory to pull the latest "
            "identity-provider record.\n"
            "- Pre-enrollment: duo_users_create_user, then associate a "
            "factor (duo_users_associate_phone_with_user / "
            "_hardware_token_with_user / _group_with_user), or call "
            "duo_users_enroll_user for a self-enrollment link. Provision a "
            "new phone first with duo_phones_create_phone + "
            "duo_phones_create_activation_code_via_sms.\n"
            "- Enrollment verification: duo_users_send_verification_push, "
            "then duo_users_retrieve_verification_push_response to confirm "
            "completion.\n\n"
            "Per-user factor listings (duo_users_retrieve_phones_by_user_id, "
            "etc.) show what's already enrolled. duo_users_delete_user and "
            "duo_users_disassociate_phone_from_user are destructive — use "
            "exact IDs, never bulk guesses.\n\n"
            "Admin activity: duo_logs_administrator_logs returns who did "
            "what administrative action and when."
        ),
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        stateless_http=True,
        json_response=True,
    )

    client_factory: Callable[[], DuoClient | None] = get_client_from_context

    from .tools import (
        groups,
        logs,
        phones,
        tokens,
        users,
        webauthn_credentials,
    )

    for mod in (
        groups,
        logs,
        phones,
        tokens,
        users,
        webauthn_credentials,
    ):
        mod.register(mcp, client_factory)

    # Spec-generated tools: every one (reads included) is off by default and is only
    # registered when the server supplies check_grant (explicit-grant gate).
    from .tools import generated, generated_shape

    def generated_factory():
        client = client_factory()
        return None if client is None else GeneratedClient(client)

    generated.register(mcp, generated_factory, check_grant=check_grant, shape=generated_shape.shape)

    return mcp
