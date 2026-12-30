# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from types import SimpleNamespace
from uuid import uuid4

import pytest

from plane.ext.models import Application
from plane.ext.oauth_validator import PlaneOAuth2Validator

pytestmark = pytest.mark.unit


@pytest.fixture
def application(monkeypatch):
    monkeypatch.setattr("plane.ext.oauth_validator.provider_enabled", lambda: True)
    return Application(
        client_type=Application.CLIENT_CONFIDENTIAL,
        authorization_grant_type=Application.GRANT_CLIENT_CREDENTIALS,
        scopes=["projects:read", "workspaces:read"],
    )


@pytest.mark.parametrize(
    ("scopes", "allowed"),
    [
        (["projects:read"], True),
        (["workspaces:read", "projects:read"], True),
        (["projects:read", "projects:write"], False),
        (["unknown:read"], False),
    ],
)
def test_scope_must_be_granted_to_application(application, scopes, allowed):
    request = SimpleNamespace(client=application)
    assert PlaneOAuth2Validator().validate_scopes(application.client_id, scopes, application, request) is allowed


@pytest.mark.parametrize("grant", ["authorization_code", "refresh_token", "password"])
def test_rejects_non_bot_grants(application, grant):
    request = SimpleNamespace(client=application, decoded_body=[("app_installation_id", str(uuid4()))])
    assert not PlaneOAuth2Validator().validate_grant_type(application.client_id, grant, application, request)


@pytest.mark.parametrize("body", [[], [("app_installation_id", "not-a-uuid")]])
def test_requires_valid_installation_id_in_body(application, body):
    request = SimpleNamespace(client=application, decoded_body=body, app_installation_id=str(uuid4()))
    assert not PlaneOAuth2Validator().validate_grant_type(
        application.client_id, "client_credentials", application, request
    )


def test_password_grant_never_authenticates_humans(application):
    validator = PlaneOAuth2Validator()
    request = SimpleNamespace(grant_type="password")
    assert not validator.authenticate_client(request)
    assert not validator.validate_user("example", "unused", application, request)


def test_rate_limit_is_shared_across_tokens_for_bot():
    from plane.api.rate_limit import ApiKeyRateThrottle

    request = SimpleNamespace(installation=object(), user=SimpleNamespace(pk=uuid4()))
    throttle = ApiKeyRateThrottle()
    assert throttle.get_cache_key(request, None) == f"api_key:bot:{request.user.pk}"


def test_user_token_rate_limit_uses_human_identity():
    from plane.api.rate_limit import ApiKeyRateThrottle

    request = SimpleNamespace(oauth_user_authenticated=True, user=SimpleNamespace(pk=uuid4()))
    assert ApiKeyRateThrottle().get_cache_key(request, None) == f"api_key:oauth-user:{request.user.pk}"


def _scope_request(slug=None, oauth_token_scope_exempt=False):
    from plane.ext.oauth_validator import _workspace_scope_ok

    view = SimpleNamespace(oauth_token_scope_exempt=oauth_token_scope_exempt)
    request = SimpleNamespace(parser_context={"kwargs": {"slug": slug} if slug else {}, "view": view})
    return _workspace_scope_ok(request, "the-workspace")


def test_workspace_scope_matches_url_slug():
    assert _scope_request(slug="the-workspace") is True


def test_workspace_scope_rejects_mismatched_slug():
    assert _scope_request(slug="other-workspace") is False


def test_workspace_scope_fails_closed_without_slug_by_default():
    assert _scope_request(slug=None, oauth_token_scope_exempt=False) is False


def test_workspace_scope_allows_slugless_route_that_opts_in():
    assert _scope_request(slug=None, oauth_token_scope_exempt=True) is True
