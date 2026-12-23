# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging
import os
from datetime import datetime
from urllib.parse import urlencode

import pytz
import requests
from django.core.cache import cache

# Module imports
from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from plane.authentication.adapter.oauth import OauthAdapter
from plane.license.utils.instance_value import get_configuration_value


class OidcOAuthProvider(OauthAdapter):
    provider = "oidc"
    scope = "openid email profile"

    def __init__(self, request, code=None, state=None, callback=None):
        self.logger = logging.getLogger("plane.authentication")
        (OIDC_CLIENT_ID, OIDC_CLIENT_SECRET, OIDC_ISSUER_URL, IS_OIDC_ENABLED) = get_configuration_value(
            [
                {
                    "key": "OIDC_CLIENT_ID",
                    "default": os.environ.get("OIDC_CLIENT_ID"),
                },
                {
                    "key": "OIDC_CLIENT_SECRET",
                    "default": os.environ.get("OIDC_CLIENT_SECRET"),
                },
                {
                    "key": "OIDC_ISSUER_URL",
                    "default": os.environ.get("OIDC_ISSUER_URL", ""),
                },
                {
                    "key": "IS_OIDC_ENABLED",
                    "default": os.environ.get("IS_OIDC_ENABLED", "0"),
                },
            ]
        )

        if not (IS_OIDC_ENABLED == "1" and OIDC_CLIENT_ID and OIDC_CLIENT_SECRET and OIDC_ISSUER_URL):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"],
                error_message="OIDC_NOT_CONFIGURED",
            )

        issuer_url = OIDC_ISSUER_URL.rstrip("/")
        discovery = self._get_discovery_document(issuer_url)
        self.token_url = discovery["token_endpoint"]
        self.userinfo_url = discovery["userinfo_endpoint"]

        redirect_uri = f"{'https' if request.is_secure() else 'http'}://{request.get_host()}/auth/oidc/callback/"
        url_params = {
            "client_id": OIDC_CLIENT_ID,
            "scope": self.scope,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
        auth_url = f"{discovery['authorization_endpoint']}?{urlencode(url_params)}"

        super().__init__(
            request,
            self.provider,
            OIDC_CLIENT_ID,
            self.scope,
            redirect_uri,
            auth_url,
            self.token_url,
            self.userinfo_url,
            OIDC_CLIENT_SECRET,
            code,
            callback=callback,
        )

    def _get_discovery_document(self, issuer_url):
        cache_key = f"oidc_discovery_{issuer_url}"
        discovery = cache.get(cache_key)
        if discovery:
            return discovery

        try:
            response = requests.get(f"{issuer_url}/.well-known/openid-configuration", timeout=10)
            response.raise_for_status()
            discovery = response.json()
            if not isinstance(discovery, dict) or not all(
                discovery.get(key) for key in ("authorization_endpoint", "token_endpoint", "userinfo_endpoint")
            ):
                raise ValueError("Invalid OIDC discovery document")
        except (requests.RequestException, ValueError, TypeError):
            self.logger.warning("Error getting OIDC discovery document")
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_DISCOVERY_FAILED"],
                error_message="OIDC_DISCOVERY_FAILED",
            )

        cache.set(cache_key, discovery, timeout=60 * 60)
        return discovery

    def set_token_data(self):
        data = {
            "code": self.code,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": self.redirect_uri,
            "grant_type": "authorization_code",
        }
        token_response = self.get_user_token(data=data)
        super().set_token_data(
            {
                "access_token": token_response.get("access_token"),
                "refresh_token": token_response.get("refresh_token", None),
                "access_token_expired_at": (
                    datetime.fromtimestamp(token_response.get("expires_in"), tz=pytz.utc)
                    if token_response.get("expires_in")
                    else None
                ),
                "refresh_token_expired_at": (
                    datetime.fromtimestamp(token_response.get("refresh_token_expired_at"), tz=pytz.utc)
                    if token_response.get("refresh_token_expired_at")
                    else None
                ),
                "id_token": token_response.get("id_token", ""),
            }
        )

    def set_user_data(self):
        user_info_response = self.get_user_response()
        # Reject unverified emails — an attacker-controlled provider could otherwise assert
        # any email to match an existing account (GHSA-7j95-vh8g-f365). Fail closed: treat
        # an absent email_verified claim the same as email_verified=false.
        if user_info_response.get("email_verified") is not True:
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"],
                error_message="OAUTH_PROVIDER_UNVERIFIED_EMAIL",
            )

        name = user_info_response.get("name", "").split(" ", 1)
        first_name = user_info_response.get("given_name") or name[0]
        last_name = user_info_response.get("family_name") or (name[1] if len(name) > 1 else "")
        user_data = {
            "email": user_info_response.get("email"),
            "user": {
                "avatar": user_info_response.get("picture"),
                "first_name": first_name,
                "last_name": last_name,
                "provider_id": user_info_response.get("sub"),
                "is_password_autoset": True,
            },
        }
        super().set_user_data(user_data)
