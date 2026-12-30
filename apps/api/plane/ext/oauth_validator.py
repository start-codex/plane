# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os
from uuid import UUID

from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from oauth2_provider.oauth2_validators import OAuth2Validator

from plane.db.models import WorkspaceMember
from plane.ext.models import AppInstallation, Application
from plane.license.utils.instance_value import get_configuration_value


def provider_enabled():
    key = "ENABLE_OAUTH_PROVIDER"
    (value,) = get_configuration_value([{"key": key, "default": os.environ.get(key, "0")}])
    return value == "1"


def active_installations():
    return AppInstallation.objects.filter(
        bot_user__is_active=True,
        bot_user__is_bot=True,
        workspace__deleted_at__isnull=True,
        application__workspace__deleted_at__isnull=True,
    )


GRANT_TYPES = {
    "client_credentials": Application.GRANT_CLIENT_CREDENTIALS,
    "authorization_code": Application.GRANT_AUTHORIZATION_CODE,
}


def grant_allowed(client, grant):
    expected = GRANT_TYPES.get("authorization_code" if grant == "refresh_token" else grant)
    return expected is not None and client.authorization_grant_type == expected


class PlaneOAuth2Validator(OAuth2Validator):
    def authenticate_client(self, request, *args, **kwargs):
        if not provider_enabled() or request.grant_type not in (*GRANT_TYPES, "refresh_token"):
            return False
        if not super().authenticate_client(request, *args, **kwargs):
            return False
        if request.grant_type != "client_credentials" and any(
            key == "app_installation_id" for key, _ in request.decoded_body
        ):
            return False
        return grant_allowed(request.client, request.grant_type) and request.client.workspace.deleted_at is None

    def validate_user(self, username, password, client, request, *args, **kwargs):
        return False

    def validate_grant_type(self, client_id, grant_type, client, request, *args, **kwargs):
        if not provider_enabled() or not grant_allowed(request.client, grant_type):
            return False
        if not super().validate_grant_type(client_id, grant_type, client, request):
            return False
        if grant_type != "client_credentials":
            return True
        try:
            (value,) = [v for k, v in request.decoded_body if k == "app_installation_id"]
            installation_id = UUID(value)
        except (ValueError, TypeError, AttributeError):
            return False
        installation = (
            active_installations().filter(pk=installation_id, application=client).select_related("bot_user").first()
        )
        if (
            not installation
            or not WorkspaceMember.objects.filter(
                workspace_id=installation.workspace_id, member_id=installation.bot_user_id, is_active=True
            ).exists()
        ):
            return False
        request.installation = installation
        return True

    def get_default_scopes(self, client_id, request, *args, **kwargs):
        return request.client.scopes

    def validate_scopes(self, client_id, scopes, client, request, *args, **kwargs):
        return (
            bool(scopes)
            and set(scopes).issubset(client.scopes)
            and super().validate_scopes(client_id, scopes, client, request)
        )

    def _create_access_token(self, expires, request, token, source_refresh_token=None):
        # Toolkit clears request.user for client_credentials in _save_bearer_token.
        if request.grant_type == "client_credentials":
            request.user = request.installation.bot_user
        return super()._create_access_token(expires, request, token, source_refresh_token)


class PlaneBearerAuthentication(OAuth2Authentication):
    grant_type = None

    def authenticate(self, request):
        if not request.headers.get("Authorization", "").lower().startswith("bearer ") or not provider_enabled():
            return None
        result = super().authenticate(request)
        if not result:
            return None
        user, token = result
        if not token.application or token.application.authorization_grant_type != self.grant_type:
            return None
        if not user or not user.is_active or user.is_bot != (self.grant_type == Application.GRANT_CLIENT_CREDENTIALS):
            return None
        if token.application.workspace.deleted_at is not None:
            return None
        return result


def _workspace_scope_ok(request, workspace_slug):
    # Routes without a `slug` kwarg are not confined to the token's workspace by URL, so they
    # must opt in explicitly (oauth_token_scope_exempt = True on the view) to stay reachable
    # without it; anything else fails closed instead of granting unscoped, cross-workspace access.
    slug = request.parser_context["kwargs"].get("slug")
    if slug:
        return slug == workspace_slug
    view = request.parser_context.get("view")
    return bool(getattr(view, "oauth_token_scope_exempt", False))


class UserTokenAuthentication(PlaneBearerAuthentication):
    grant_type = Application.GRANT_AUTHORIZATION_CODE

    def authenticate(self, request):
        result = super().authenticate(request)
        if not result:
            return None
        _, token = result
        if not _workspace_scope_ok(request, token.application.workspace.slug):
            return None
        request.oauth_user_authenticated = True
        return result


class BotAuthentication(PlaneBearerAuthentication):
    grant_type = Application.GRANT_CLIENT_CREDENTIALS

    def authenticate(self, request):
        result = super().authenticate(request)
        if not result:
            return None
        user, token = result
        installation = (
            active_installations()
            .select_related("workspace")
            .filter(bot_user=user, application_id=token.application_id)
            .first()
        )
        if not installation or not WorkspaceMember.objects.filter(
            workspace=installation.workspace, member=user, is_active=True
        ).exists():
            return None
        if not _workspace_scope_ok(request, installation.workspace.slug):
            return None
        request.installation = installation
        return result
