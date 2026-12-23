# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import hashlib
import hmac
import json
import re
from urllib.parse import urlparse

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import WorkspaceGiteaConfigSerializer
from plane.app.views.base import BaseAPIView
from plane.db.models import Issue, IssueLink, Workspace, WorkspaceGiteaConfig


ISSUE_IDENTIFIER_PATTERN = re.compile(r"([A-Z][A-Z0-9]*)-(\d+)", re.IGNORECASE)


def _url_origin_matches(url, base_url):
    """True if url's scheme+host+port match base_url's (an http(s) link).

    Rejects anything with a backslash, whitespace/control characters, or
    userinfo (user:pass@host) before parsing: Python's urlparse treats a
    backslash as an ordinary character inside the authority, but browsers
    (WHATWG URL) normalize it to a slash, so e.g.
    "https://attacker.com\\@git.example.com/x" parses here as hostname
    git.example.com (same-origin) while a browser that later opens the
    stored link actually navigates to attacker.com.
    """
    if any(c in url for c in "\\") or any(c.isspace() or ord(c) < 0x20 for c in url):
        return False
    try:
        parsed = urlparse(url)
        base = urlparse(base_url)
        if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
            return False
        if parsed.scheme not in ("http", "https"):
            return False
        return (parsed.scheme, parsed.hostname, parsed.port) == (base.scheme, base.hostname, base.port)
    except ValueError:
        return False


class WorkspaceGiteaConfigEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        config = WorkspaceGiteaConfig.objects.get(workspace__slug=slug)
        serializer = WorkspaceGiteaConfigSerializer(config, context={"workspace_slug": slug})
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        return self._save_config(request, slug, partial=True)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        return self._save_config(request, slug, partial=True)

    def _save_config(self, request, slug, partial):
        workspace = Workspace.objects.get(slug=slug)
        config = WorkspaceGiteaConfig.objects.filter(workspace=workspace).first()
        is_new = config is None
        serializer = WorkspaceGiteaConfigSerializer(
            config,
            data=request.data,
            partial=partial if config else False,
            context={"workspace_slug": slug},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Read regenerate_secret from validated_data (DRF's parsed boolean), not
        # raw request.data: a value DRF coerces to False, e.g. the string
        # "false", would otherwise still be truthy under bool() and could be
        # used to reveal the existing secret on what looks like a plain update.
        # webhook_secret is only revealed on creation and regeneration, never on
        # a plain update, mirroring WebhookSerializer.
        regenerate_secret = serializer.validated_data.get("regenerate_secret", False)
        serializer.context["show_secret_key"] = is_new or regenerate_secret

        serializer.save(workspace=workspace)
        return Response(serializer.data, status=status.HTTP_200_OK if config else status.HTTP_201_CREATED)


class WorkspaceGiteaWebhookEndpoint(BaseAPIView):
    permission_classes = [AllowAny]

    def post(self, request, slug):
        try:
            config = WorkspaceGiteaConfig.objects.get(workspace__slug=slug, is_enabled=True)
        except WorkspaceGiteaConfig.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        event_type = (
            request.headers.get("X-Gitea-Event")
            or request.headers.get("X-Forgejo-Event-Type")
            or request.headers.get("X-Gitea-Event-Type")
            or ""
        ).lower()
        if event_type != "pull_request":
            return Response(status=status.HTTP_200_OK)

        signature = next(
            (
                value
                for header in ("X-Gitea-Signature", "X-Forgejo-Signature")
                if (value := request.headers.get(header))
            ),
            None,
        )
        raw_body = request.body
        expected_signature = hmac.new(
            config.webhook_secret.encode(), raw_body, hashlib.sha256
        ).hexdigest()
        if not signature or not hmac.compare_digest(expected_signature, signature):
            return Response(status=status.HTTP_401_UNAUTHORIZED)

        try:
            payload = json.loads(raw_body)
        except (TypeError, ValueError):
            return Response(status=status.HTTP_400_BAD_REQUEST)

        pull_request = payload.get("pull_request") or {}
        head = pull_request.get("head") or {}
        base = pull_request.get("base") or {}
        base_repo = base.get("repo") or {}
        head_repo = head.get("repo") or {}
        repository = payload.get("repository") or {}
        title = pull_request.get("title") or ""
        head_ref = head.get("ref") or ""
        pr_url = pull_request.get("html_url") or pull_request.get("url") or ""
        pr_number = pull_request.get("number", payload.get("number"))
        if not pr_url or pr_number is None:
            return Response(status=status.HTTP_200_OK)

        # Defense in depth: a validly signed payload should only ever link to
        # the Gitea/Forgejo instance this config points at. Reject anything
        # else instead of storing an arbitrary stored link on the issue.
        if not _url_origin_matches(pr_url, config.base_url):
            return Response(status=status.HTTP_200_OK)

        try:
            pr_number = int(pr_number)
        except (TypeError, ValueError):
            return Response(status=status.HTTP_200_OK)

        action = str(payload.get("action") or "").lower()
        pull_request_state = str(pull_request.get("state") or "").lower()
        if pull_request.get("merged") is True:
            state = "merged"
        elif pull_request_state == "closed" or action == "closed":
            state = "closed"
        else:
            state = "open"

        issue = self._resolve_issue(slug, head_ref, title)
        if issue is None:
            return Response(status=status.HTTP_200_OK)

        repository_full_name = (
            base_repo.get("full_name")
            or repository.get("full_name")
            or head_repo.get("full_name")
            or ""
        )
        if not repository_full_name:
            return Response(status=status.HTTP_200_OK)

        metadata = {
            "source": "gitea",
            "pr_number": pr_number,
            "state": state,
            "branch": head_ref,
            "repository": repository_full_name,
        }
        # Scope the lookup by repository too: a workspace's Gitea config is
        # shared across every repository that points a webhook at it, so two
        # different repos can both have a PR #<n> for the same issue without
        # one overwriting the other's link.
        issue_link = IssueLink.objects.filter(
            issue=issue,
            metadata__source="gitea",
            metadata__pr_number=pr_number,
            metadata__repository=repository_full_name,
        ).first()
        if issue_link:
            issue_link.title = title
            issue_link.url = pr_url
            issue_link.metadata = {**(issue_link.metadata or {}), **metadata}
            issue_link.save()
        else:
            IssueLink.objects.create(
                issue=issue,
                project=issue.project,
                workspace=issue.workspace,
                title=title,
                url=pr_url,
                metadata=metadata,
            )

        return Response(status=status.HTTP_200_OK)

    @staticmethod
    def _resolve_issue(slug, head_ref, title):
        candidates = ISSUE_IDENTIFIER_PATTERN.findall(head_ref)
        if not candidates:
            candidates = ISSUE_IDENTIFIER_PATTERN.findall(title)

        for project_identifier, sequence_id in candidates:
            try:
                return Issue.objects.get(
                    project__identifier=project_identifier.upper(),
                    project__workspace__slug=slug,
                    sequence_id=int(sequence_id),
                )
            except Issue.DoesNotExist:
                continue
        return None
