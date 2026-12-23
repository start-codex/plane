# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
webhook_secret is the HMAC signing secret used to verify incoming Gitea/Forgejo
webhooks. It must only be revealed on creation and secret regeneration, never
on a plain GET/update, mirroring WebhookEndpoint's secret_key handling (see
test_webhook_secret_key_scope_app.py).
"""

import pytest
from rest_framework import status

from plane.app.serializers import WorkspaceGiteaConfigSerializer
from plane.db.models import WorkspaceGiteaConfig


def _config_url(slug):
    return f"/api/workspaces/{slug}/gitea-config/"


def _make_config(workspace, base_url="https://git.example.com"):
    return WorkspaceGiteaConfig.objects.create(workspace=workspace, base_url=base_url)


@pytest.mark.contract
class TestGiteaConfigSecretKeyScope:
    @pytest.mark.django_db
    def test_get_does_not_leak_webhook_secret(self, session_client, workspace):
        _make_config(workspace)

        response = session_client.get(_config_url(workspace.slug))

        assert response.status_code == status.HTTP_200_OK
        assert "webhook_secret" not in response.json()

    @pytest.mark.django_db
    def test_update_without_regenerate_does_not_leak_webhook_secret(self, session_client, workspace):
        _make_config(workspace)

        response = session_client.post(
            _config_url(workspace.slug), {"base_url": "https://git2.example.com"}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        assert "webhook_secret" not in response.json()
        assert response.json()["base_url"] == "https://git2.example.com"

    @pytest.mark.django_db
    def test_regenerate_secret_as_string_false_does_not_leak_webhook_secret(self, session_client, workspace):
        # bool("false") is True in Python; this must be read through DRF's
        # parsed boolean, not bool(request.data[...]), or sending the literal
        # JSON string "false" would reveal the existing secret on an update
        # that never asked to regenerate it.
        _make_config(workspace)

        response = session_client.post(
            _config_url(workspace.slug),
            {"base_url": "https://git2.example.com", "regenerate_secret": "false"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert "webhook_secret" not in response.json()

    @pytest.mark.django_db
    def test_webhook_secret_cannot_be_set_by_client(self, session_client, workspace):
        response = session_client.post(
            _config_url(workspace.slug),
            {"base_url": "https://git.example.com", "webhook_secret": "attacker-chosen-secret"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        config = WorkspaceGiteaConfig.objects.get(workspace=workspace)
        assert config.webhook_secret != "attacker-chosen-secret"

    @pytest.mark.django_db
    def test_create_reveals_webhook_secret(self, session_client, workspace):
        response = session_client.post(
            _config_url(workspace.slug), {"base_url": "https://git.example.com"}, format="json"
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json().get("webhook_secret")

    @pytest.mark.django_db
    def test_regenerate_reveals_webhook_secret(self, session_client, workspace):
        config = _make_config(workspace)
        old_secret = config.webhook_secret

        response = session_client.post(
            _config_url(workspace.slug),
            {"base_url": config.base_url, "regenerate_secret": True},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body.get("webhook_secret")
        assert body["webhook_secret"] != old_secret

    @pytest.mark.django_db
    def test_serializer_hides_secret_by_default_and_reveals_with_flag(self, workspace):
        config = _make_config(workspace)

        assert "webhook_secret" not in WorkspaceGiteaConfigSerializer(config).data
        revealed = WorkspaceGiteaConfigSerializer(config, context={"show_secret_key": True}).data
        assert revealed["webhook_secret"] == config.webhook_secret
