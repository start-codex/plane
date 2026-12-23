# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Regression coverage for the Epics review findings.

1. ``IssueListEndpoint.get`` / ``IssueViewSet.get_queryset`` /
   ``IssueDetailEndpoint`` used to branch epic-vs-issue behaviour on
   ``"/epics" in request.path``, a substring check against a URL built from the
   user-chosen, free-form workspace ``slug``. A workspace slugged e.g.
   ``epicstudio`` produces paths like
   ``/api/workspaces/epicstudio/projects/<id>/issues/...``, which contains the
   literal substring ``/epics`` right after ``/workspaces``, so every regular
   Issue endpoint in that workspace was silently treated as an Epic endpoint
   (filtered to ``type__is_epic=True``, hiding every normal issue). The fix
   dispatches on ``request.resolver_match.url_name`` instead, which is set by
   the URL conf and never derived from user input.

2. Those same views only ever *included* epics on an epics route; they never
   *excluded* them on the plain issues route (unlike ``IssueArchiveViewSet``,
   which already did this correctly). So every Epic issue leaked into the
   regular project Issues list alongside normal work items. The fix adds the
   same ``Q(type__isnull=True) | Q(type__is_epic=False)`` exclusion to the
   non-epic branch of those views.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueType,
    Project,
    ProjectIssueType,
    ProjectMember,
    User,
    Workspace,
    WorkspaceMember,
)


def issues_list_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issues/"


def issue_detail_url(slug, project_id, issue_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issues/{issue_id}/"


def issue_list_endpoint_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issues/list/"


def epics_list_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/epics/"


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    """``list()``/``retrieve()`` dispatch recent_visited_task/issue_activity."""


def _make_user(prefix):
    unique_id = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{unique_id}@plane.so",
        username=f"{prefix}_{unique_id}",
        first_name=prefix.title(),
        last_name="User",
    )
    user.set_password("test-password")
    user.save()
    return user


@pytest.fixture
def owner(db):
    return _make_user("owner")


@pytest.fixture
def owner_client(owner):
    client = APIClient()
    client.force_authenticate(user=owner)
    return client


def _make_project(name, identifier, workspace, owner):
    project = Project.objects.create(name=name, identifier=identifier, workspace=workspace, created_by=owner)
    ProjectMember.objects.create(project=project, member=owner, workspace=workspace, role=20)
    return project


@pytest.mark.contract
class TestEpicLikeWorkspaceSlugDoesNotBreakIssues:
    """A workspace slug that merely *starts with* "epics" must not change
    behaviour on the plain /issues/ endpoints (finding #1)."""

    @pytest.fixture
    def epic_slugged_workspace(self, db, owner):
        workspace = Workspace.objects.create(
            name="Epic Studio", owner=owner, slug=f"epicstudio-{uuid4().hex[:8]}"
        )
        WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20)
        return workspace

    @pytest.fixture
    def project(self, epic_slugged_workspace, owner):
        return _make_project("Regular Project", "REG", epic_slugged_workspace, owner)

    @pytest.fixture
    def plain_issue(self, epic_slugged_workspace, project):
        return Issue.objects.create(name="A perfectly normal issue", project=project, workspace=epic_slugged_workspace)

    @pytest.mark.django_db
    def test_issue_list_endpoint_still_returns_the_issue(
        self, owner_client, epic_slugged_workspace, project, plain_issue
    ):
        url = issue_list_endpoint_url(epic_slugged_workspace.slug, project.id)
        response = owner_client.get(url, {"issues": str(plain_issue.id)})

        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        returned_ids = {str(row["id"]) for row in response.data}
        assert str(plain_issue.id) in returned_ids, (
            f"Workspace slug {epic_slugged_workspace.slug!r} caused the issue to be "
            f"misclassified as an epic and hidden: {response.data!r}"
        )

    @pytest.mark.django_db
    def test_issue_viewset_list_still_returns_the_issue(
        self, owner_client, epic_slugged_workspace, project, plain_issue
    ):
        url = issues_list_url(epic_slugged_workspace.slug, project.id)
        response = owner_client.get(url)

        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        returned_ids = {str(row["id"]) for row in response.data["results"]}
        assert str(plain_issue.id) in returned_ids, (
            f"Workspace slug {epic_slugged_workspace.slug!r} caused the main issues "
            f"list to come back empty: {response.data!r}"
        )

    @pytest.mark.django_db
    def test_issue_retrieve_is_not_404(self, owner_client, epic_slugged_workspace, project, plain_issue):
        url = issue_detail_url(epic_slugged_workspace.slug, project.id, plain_issue.id)
        response = owner_client.get(url)

        assert response.status_code == status.HTTP_200_OK, (
            f"Workspace slug {epic_slugged_workspace.slug!r} caused a 404 on a "
            f"perfectly normal issue: got {response.status_code}, "
            f"{getattr(response, 'data', None)!r}"
        )


@pytest.mark.contract
class TestEpicsDoNotLeakIntoThePlainIssuesView:
    """An Epic-typed issue must not appear in the regular Issues list, and a
    regular issue must not appear in the Epics list (finding #2)."""

    @pytest.fixture
    def workspace(self, db, owner):
        workspace = Workspace.objects.create(name="Normal Workspace", owner=owner, slug=f"normal-ws-{uuid4().hex[:8]}")
        WorkspaceMember.objects.create(workspace=workspace, member=owner, role=20)
        return workspace

    @pytest.fixture
    def project(self, workspace, owner):
        return _make_project("Normal Project", "NRM", workspace, owner)

    @pytest.fixture
    def epic_type(self, workspace, project):
        issue_type = IssueType.objects.create(workspace=workspace, name="Epic", is_epic=True)
        ProjectIssueType.objects.create(project=project, issue_type=issue_type, workspace=workspace)
        return issue_type

    @pytest.fixture
    def epic_issue(self, workspace, project, epic_type):
        return Issue.objects.create(name="A big epic", project=project, workspace=workspace, type=epic_type)

    @pytest.fixture
    def plain_issue(self, workspace, project):
        return Issue.objects.create(name="A regular work item", project=project, workspace=workspace)

    @pytest.mark.django_db
    def test_plain_issues_list_excludes_epics(
        self, owner_client, workspace, project, epic_issue, plain_issue
    ):
        url = issues_list_url(workspace.slug, project.id)
        response = owner_client.get(url)

        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        returned_ids = {str(row["id"]) for row in response.data["results"]}
        assert str(plain_issue.id) in returned_ids
        assert str(epic_issue.id) not in returned_ids, (
            f"Epic issue leaked into the plain issues list: {response.data!r}"
        )

    @pytest.mark.django_db
    def test_epics_list_excludes_plain_issues(
        self, owner_client, workspace, project, epic_issue, plain_issue
    ):
        url = epics_list_url(workspace.slug, project.id)
        response = owner_client.get(url)

        assert response.status_code == status.HTTP_200_OK, (
            f"Got {response.status_code}: {getattr(response, 'data', None)!r}"
        )
        returned_ids = {str(row["id"]) for row in response.data["results"]}
        assert str(epic_issue.id) in returned_ids
        assert str(plain_issue.id) not in returned_ids, (
            f"A regular issue leaked into the epics list: {response.data!r}"
        )
