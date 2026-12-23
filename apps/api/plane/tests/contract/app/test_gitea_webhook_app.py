# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import hashlib
import hmac
import json

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueLink, Project, WorkspaceGiteaConfig


WEBHOOK_SECRET = "gitea-test-secret"


@pytest.fixture
def project(db, workspace, create_user):
    return Project.objects.create(name="Gitea Project", identifier="GIT", workspace=workspace, created_by=create_user)


@pytest.fixture
def issue(db, workspace, project, create_user):
    return Issue.objects.create(name="Gitea issue", workspace=workspace, project=project, created_by=create_user)


@pytest.fixture
def config(db, workspace):
    return WorkspaceGiteaConfig.objects.create(
        workspace=workspace,
        base_url="https://git.example.com",
        webhook_secret=WEBHOOK_SECRET,
    )


def _payload(*, branch="GIT-1", title="GIT-1 Implement integration", state="open", merged=False, action="opened"):
    return {
        "action": action,
        "pull_request": {
            "number": 42,
            "title": title,
            "html_url": "https://git.example.com/acme/project/pulls/42",
            "head": {"ref": branch, "repo": {"full_name": "acme/project"}},
            "base": {"repo": {"full_name": "acme/project"}},
            "merged": merged,
            "state": state,
        },
    }


def _webhook(client, workspace, payload, *, signature=WEBHOOK_SECRET, event="pull_request"):
    raw_body = json.dumps(payload, separators=(",", ":")).encode()
    headers = {"HTTP_X_GITEA_EVENT": event}
    if signature is not None:
        headers["HTTP_X_GITEA_SIGNATURE"] = hmac.new(
            WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256
        ).hexdigest() if signature == WEBHOOK_SECRET else signature
    return client.generic(
        "POST",
        f"/api/workspaces/{workspace.slug}/gitea-webhook/",
        data=raw_body,
        content_type="application/json",
        **headers,
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestGiteaWebhook:
    def test_valid_signature_creates_issue_link(self, workspace, issue, config):
        response = _webhook(APIClient(), workspace, _payload())

        assert response.status_code == status.HTTP_200_OK
        link = IssueLink.objects.get(issue=issue)
        assert link.title == "GIT-1 Implement integration"
        assert link.url == "https://git.example.com/acme/project/pulls/42"
        assert link.metadata == {
            "source": "gitea",
            "pr_number": 42,
            "state": "open",
            "branch": "GIT-1",
            "repository": "acme/project",
        }

    def test_valid_signature_updates_existing_issue_link(self, workspace, issue, config):
        client = APIClient()
        first_response = _webhook(client, workspace, _payload())
        assert first_response.status_code == status.HTTP_200_OK
        link = IssueLink.objects.get(issue=issue)

        response = _webhook(
            client,
            workspace,
            _payload(state="closed", merged=True, action="closed", title="GIT-1 Merged integration"),
        )

        assert response.status_code == status.HTTP_200_OK
        assert IssueLink.objects.filter(issue=issue).count() == 1
        link.refresh_from_db()
        assert link.id == IssueLink.objects.get(issue=issue).id
        assert link.title == "GIT-1 Merged integration"
        assert link.metadata["state"] == "merged"

    @pytest.mark.parametrize("signature", ["invalid-signature", None])
    def test_invalid_or_missing_signature_returns_unauthorized(self, workspace, issue, config, signature):
        response = _webhook(APIClient(), workspace, _payload(), signature=signature)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not IssueLink.objects.filter(issue=issue).exists()

    def test_non_pull_request_event_is_ignored(self, workspace, issue, config):
        response = _webhook(APIClient(), workspace, _payload(), event="push", signature=None)

        assert response.status_code == status.HTTP_200_OK
        assert not IssueLink.objects.filter(issue=issue).exists()

    def test_unrecognized_branch_and_title_are_ignored(self, workspace, issue, config):
        response = _webhook(
            APIClient(),
            workspace,
            _payload(branch="feature/no-work-item", title="Documentation cleanup"),
        )

        assert response.status_code == status.HTTP_200_OK
        assert not IssueLink.objects.filter(issue=issue).exists()

    def test_workspace_without_config_returns_not_found(self, workspace):
        response = _webhook(APIClient(), workspace, _payload(), signature=None)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_pr_url_from_a_different_origin_is_ignored(self, workspace, issue, config):
        payload = _payload()
        payload["pull_request"]["html_url"] = "https://attacker.example.com/acme/project/pulls/42"

        response = _webhook(APIClient(), workspace, payload)

        assert response.status_code == status.HTTP_200_OK
        assert not IssueLink.objects.filter(issue=issue).exists()

    def test_pr_url_with_backslash_userinfo_trick_is_ignored(self, workspace, issue, config):
        # urlparse treats "\" as an ordinary character in the authority, so
        # this parses as hostname git.example.com (matching base_url) even
        # though a browser normalizes the backslash to a slash and would
        # navigate to attacker.com instead.
        payload = _payload()
        payload["pull_request"]["html_url"] = "https://attacker.com\\@git.example.com/acme/project/pulls/42"

        response = _webhook(APIClient(), workspace, payload)

        assert response.status_code == status.HTTP_200_OK
        assert not IssueLink.objects.filter(issue=issue).exists()

    def test_missing_repository_identity_is_ignored(self, workspace, issue, config):
        payload = _payload()
        del payload["pull_request"]["head"]["repo"]
        del payload["pull_request"]["base"]["repo"]

        response = _webhook(APIClient(), workspace, payload)

        assert response.status_code == status.HTTP_200_OK
        assert not IssueLink.objects.filter(issue=issue).exists()

    def test_same_pr_number_from_different_repos_does_not_overwrite(self, workspace, issue, config):
        client = APIClient()
        first = _payload()
        first["pull_request"]["head"]["repo"]["full_name"] = "acme/repo-one"
        first["pull_request"]["base"]["repo"]["full_name"] = "acme/repo-one"
        first["pull_request"]["html_url"] = "https://git.example.com/acme/repo-one/pulls/42"
        assert _webhook(client, workspace, first).status_code == status.HTTP_200_OK

        second = _payload(title="GIT-1 Same number, other repo")
        second["pull_request"]["head"]["repo"]["full_name"] = "acme/repo-two"
        second["pull_request"]["base"]["repo"]["full_name"] = "acme/repo-two"
        second["pull_request"]["html_url"] = "https://git.example.com/acme/repo-two/pulls/42"
        assert _webhook(client, workspace, second).status_code == status.HTTP_200_OK

        links = IssueLink.objects.filter(issue=issue).order_by("metadata__repository")
        assert links.count() == 2
        assert [link.metadata["repository"] for link in links] == ["acme/repo-one", "acme/repo-two"]
