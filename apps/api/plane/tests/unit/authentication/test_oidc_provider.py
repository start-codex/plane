# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import Mock, patch

import pytest
import requests
from django.core.cache import cache
from django.test import RequestFactory

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from plane.authentication.provider.oauth.oidc import OidcOAuthProvider
from plane.db.models import User


ISSUER_URL = "https://idp.example.com/application/o/plane"
DISCOVERY_DOCUMENT = {
    "authorization_endpoint": f"{ISSUER_URL}/authorize",
    "token_endpoint": f"{ISSUER_URL}/token",
    "userinfo_endpoint": f"{ISSUER_URL}/userinfo",
}
USER_INFO = {
    "email": "oidc-user@example.com",
    "email_verified": True,
    "name": "OIDC User",
    "picture": "",
    "sub": "subject-123",
}


def _response(payload, *, error=None):
    response = Mock()
    response.raise_for_status.side_effect = error
    response.json.return_value = payload
    return response


@pytest.fixture(autouse=True)
def oidc_environment(settings, monkeypatch):
    settings.SKIP_ENV_VAR = False
    monkeypatch.setenv("IS_OIDC_ENABLED", "1")
    monkeypatch.setenv("OIDC_CLIENT_ID", "client-id")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("OIDC_ISSUER_URL", ISSUER_URL)
    monkeypatch.setenv("ENABLE_SIGNUP", "1")
    cache.clear()
    yield
    cache.clear()


def _provider():
    return OidcOAuthProvider(
        request=RequestFactory().get("/", HTTP_USER_AGENT="Mozilla/5.0"),
        code="authorization-code",
    )


@pytest.mark.unit
@pytest.mark.django_db
def test_oidc_signup_and_existing_user_login():
    discovery = _response(DISCOVERY_DOCUMENT)
    user_info = _response(USER_INFO)
    token = _response({"access_token": "access-token", "expires_in": 3600})

    with (
        patch("plane.authentication.provider.oauth.oidc.requests.get", side_effect=[discovery, user_info]),
        patch("plane.authentication.provider.oauth.oidc.requests.post", return_value=token),
    ):
        user = _provider().authenticate()

    assert user.email == USER_INFO["email"]
    assert User.objects.filter(email=USER_INFO["email"]).count() == 1

    with (
        patch("plane.authentication.provider.oauth.oidc.requests.get", return_value=user_info),
        patch("plane.authentication.provider.oauth.oidc.requests.post", return_value=token),
    ):
        existing_user = _provider().authenticate()

    assert existing_user.pk == user.pk
    assert User.objects.filter(email=USER_INFO["email"]).count() == 1


@pytest.mark.unit
@pytest.mark.parametrize("email_verified", [False, None], ids=["false", "missing"])
@pytest.mark.django_db
def test_oidc_rejects_unverified_email(email_verified):
    user_info = {**USER_INFO}
    if email_verified is None:
        user_info.pop("email_verified")
    else:
        user_info["email_verified"] = email_verified

    with (
        patch(
            "plane.authentication.provider.oauth.oidc.requests.get",
            side_effect=[_response(DISCOVERY_DOCUMENT), _response(user_info)],
        ),
        patch(
            "plane.authentication.provider.oauth.oidc.requests.post",
            return_value=_response({"access_token": "access-token"}),
        ),
    ):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider().authenticate()

    assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"]


@pytest.mark.unit
def test_oidc_discovery_failure():
    with patch(
        "plane.authentication.provider.oauth.oidc.requests.get",
        side_effect=requests.Timeout,
    ):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider()

    assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["OIDC_DISCOVERY_FAILED"]


@pytest.mark.unit
@pytest.mark.parametrize("enabled,missing_key", [("0", None), ("1", "OIDC_CLIENT_SECRET")])
def test_oidc_not_configured(enabled, missing_key, monkeypatch):
    monkeypatch.setenv("IS_OIDC_ENABLED", enabled)
    if missing_key:
        monkeypatch.delenv(missing_key)

    with pytest.raises(AuthenticationException) as exc_info:
        _provider()

    assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]


@pytest.mark.unit
def test_oidc_discovery_is_cached():
    discovery_response = _response(DISCOVERY_DOCUMENT)

    with patch(
        "plane.authentication.provider.oauth.oidc.requests.get",
        return_value=discovery_response,
    ) as get:
        _provider()
        _provider()

    get.assert_called_once_with(f"{ISSUER_URL}/.well-known/openid-configuration", timeout=10)
