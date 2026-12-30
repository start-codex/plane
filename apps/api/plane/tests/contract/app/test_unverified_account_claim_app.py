# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The first proof of an account's mailbox ends the access of whoever signed it up.

Anyone can password-sign-up an email they don't own. Before the fix, the owner's first magic code,
OAuth or password-reset sign-in verified the account but left the sign-up password, its sessions
and its API tokens working.
"""

import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import smart_bytes
from django.utils.http import urlsafe_base64_encode
from oauth2_provider.models import get_access_token_model, get_grant_model, get_refresh_token_model

from plane.db.models import APIToken, User
from plane.ext.models import AppInstallation, Application
from plane.license.models import Instance, InstanceAdmin
from plane.settings.redis import redis_instance
from plane.tests.factories import WorkspaceFactory

EMAIL = "claimed@plane.so"
SIGNUP_PASSWORD = "Sign-up-pass-123!"
ME_URL = "/api/users/me/"


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0")


@pytest.fixture(autouse=True)
def _clean_state():
    cache.delete_pattern("throttle_authentication_*")
    redis_instance().delete(f"magic_{EMAIL}", f"magic_{EMAIL}:issued")
    yield
    cache.delete_pattern("throttle_authentication_*")


@pytest.fixture
def setup_instance(db):
    return Instance.objects.create(
        instance_name="Test Instance",
        instance_id=str(uuid4()),
        current_version="1.0.0",
        domain="http://localhost:8000",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture
def signed_up(db, setup_instance):
    """An unverified password account with a live session and an API token, as an attacker leaves it."""
    user = User.objects.create(email=EMAIL, username="claimed")
    user.set_password(SIGNUP_PASSWORD)
    user.save()
    client = browser()
    response = client.post(reverse("sign-in"), {"email": EMAIL, "password": SIGNUP_PASSWORD})
    assert "error_code" not in response.url
    assert client.get(ME_URL).status_code == 200
    return user, client, APIToken.objects.create(user=user)


@patch("plane.bgtasks.magic_link_code_task.magic_link.delay")
def magic_sign_in(_mock):
    redis_instance().delete(f"magic_{EMAIL}", f"magic_{EMAIL}:issued")
    browser().post(reverse("magic-generate"), {"email": EMAIL}, content_type="application/json")
    code = json.loads(redis_instance().get(f"magic_{EMAIL}"))["token"]
    client = browser()
    response = client.post(reverse("magic-sign-in"), {"email": EMAIL, "code": code})
    assert "error_code" not in response.url
    return client


def assert_access(user, old_client, token, kept):
    user.refresh_from_db()
    token.refresh_from_db()
    assert user.check_password(SIGNUP_PASSWORD) is kept
    assert (old_client.get(ME_URL).status_code == 200) is kept
    assert token.is_active is kept


@pytest.mark.contract
@pytest.mark.django_db
class TestUnverifiedAccountClaim:
    def test_magic_sign_in_ends_sign_up_access(self, signed_up):
        user, old_client, token = signed_up

        new_client = magic_sign_in()

        assert_access(user, old_client, token, kept=False)
        assert user.is_email_verified is True
        assert new_client.get(ME_URL).status_code == 200
        # the owner's token list shows the deactivated token as inactive
        tokens = new_client.get("/api/users/api-tokens/").json()
        assert [t["is_active"] for t in tokens if t["id"] == str(token.id)] == [False]

    def test_magic_sign_in_revokes_oauth_tokens_and_grants(self, signed_up):
        # The sign-up attacker could have authorized an OAuth app against this account too;
        # those credentials must not outlive the claim any more than a plain API token does.
        user, _old_client, _token = signed_up
        app = Application.objects.create(
            name="Attacker App",
            client_type=Application.CLIENT_CONFIDENTIAL,
            authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
            workspace=WorkspaceFactory(owner=user),
            redirect_uris="https://example.com/callback",
            scopes=["workspaces:read"],
        )
        AccessToken, RefreshToken, Grant = get_access_token_model(), get_refresh_token_model(), get_grant_model()
        access_token = AccessToken.objects.create(
            user=user,
            application=app,
            token="unverified-access-token",
            expires=timezone.now() + timedelta(days=1),
            scope="workspaces:read",
        )
        RefreshToken.objects.create(
            user=user, application=app, token="unverified-refresh-token", access_token=access_token
        )
        Grant.objects.create(
            user=user,
            application=app,
            code="unverified-grant-code",
            expires=timezone.now() + timedelta(minutes=5),
            redirect_uri="https://example.com/callback",
            scope="workspaces:read",
        )

        magic_sign_in()

        assert not AccessToken.objects.filter(user=user).exists()
        assert not RefreshToken.objects.filter(user=user).exists()
        assert not Grant.objects.filter(user=user).exists()

    def test_magic_sign_in_revokes_published_apps_and_installations(self, signed_up):
        # The sign-up attacker could have published its own app (holding its plaintext client
        # secret) and, separately, gotten itself made admin of some other workspace and
        # installed someone else's app there. Neither should outlive the claim.
        user, _old_client, _token = signed_up
        own_workspace = WorkspaceFactory(owner=user)
        published_app = Application.objects.create(
            name="Attacker's Own App",
            client_type=Application.CLIENT_CONFIDENTIAL,
            authorization_grant_type=Application.GRANT_CLIENT_CREDENTIALS,
            workspace=own_workspace,
            user=user,
            redirect_uris="",
            scopes=["read"],
        )
        own_installation = AppInstallation.install(published_app, own_workspace, user)

        other_workspace = WorkspaceFactory()
        other_app = Application.objects.create(
            name="Someone Else's App",
            client_type=Application.CLIENT_CONFIDENTIAL,
            authorization_grant_type=Application.GRANT_CLIENT_CREDENTIALS,
            workspace=other_workspace,
            redirect_uris="",
            scopes=["read"],
        )
        installed_elsewhere = AppInstallation.install(other_app, other_workspace, user)

        magic_sign_in()

        assert not Application.objects.filter(pk=published_app.pk).exists()
        assert not AppInstallation.objects.filter(pk=own_installation.pk).exists()

        assert not AppInstallation.objects.filter(pk=installed_elsewhere.pk).exists()
        assert Application.objects.filter(pk=other_app.pk).exists()
        bot = installed_elsewhere.bot_user
        bot.refresh_from_db()
        assert bot.is_active is False

    def test_verified_account_keeps_its_access(self, signed_up):
        user, old_client, token = signed_up
        User.objects.filter(id=user.id).update(is_email_verified=True)

        magic_sign_in()

        assert_access(user, old_client, token, kept=True)

    def test_instance_admin_keeps_its_access(self, signed_up, setup_instance):
        user, old_client, token = signed_up
        InstanceAdmin.objects.create(user=user, instance=setup_instance)

        magic_sign_in()

        assert_access(user, old_client, token, kept=True)

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_ends_sign_up_access(self, signed_up, prefix):
        user, old_client, token = signed_up

        response = reset_password(user, prefix)

        assert "error_code" not in response.url
        assert_access(user, old_client, token, kept=False)
        assert user.check_password(NEW_PASSWORD) and user.is_email_verified

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_password_reset_keeps_instance_admin_tokens(self, signed_up, setup_instance, prefix):
        user, _, token = signed_up
        InstanceAdmin.objects.create(user=user, instance=setup_instance)

        reset_password(user, prefix)

        # sessions end on any password change; the claim cleanup's token revocation is skipped
        token.refresh_from_db()
        assert token.is_active
        user.refresh_from_db()
        assert user.check_password(NEW_PASSWORD) and user.is_email_verified

    @pytest.mark.parametrize("prefix", ["/auth/", "/auth/spaces/"])
    def test_failed_cleanup_leaves_account_unverified(self, signed_up, prefix):
        user, _, _ = signed_up
        view = "app" if prefix == "/auth/" else "space"

        with patch(
            f"plane.authentication.views.{view}.password_management.end_unverified_access",
            side_effect=RuntimeError,
        ):
            with pytest.raises(RuntimeError):
                reset_password(user, prefix)

        user.refresh_from_db()
        assert user.is_email_verified is False


NEW_PASSWORD = "Owner-chosen-456!"


def reset_password(user, prefix):
    user.refresh_from_db()  # the token hashes last_login, which the sign-in changed
    uidb64 = urlsafe_base64_encode(smart_bytes(user.id))
    reset_token = PasswordResetTokenGenerator().make_token(user)
    return browser().post(
        f"{prefix}reset-password/{uidb64}/{reset_token}/",
        {"password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
    )
