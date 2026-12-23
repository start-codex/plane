# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Initiative,
    InitiativeProject,
    Issue,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)


def _guest_client(workspace, project):
    unique_id = uuid4().hex[:8]
    guest = User.objects.create(email=f"guest-{unique_id}@plane.so", username=f"guest_{unique_id}")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, workspace=workspace, role=5)
    client = APIClient()
    client.force_authenticate(user=guest)
    return client


def _member_client(workspace):
    """A plain workspace MEMBER (role=15) with no ProjectMember rows of their own."""
    unique_id = uuid4().hex[:8]
    member = User.objects.create(email=f"member-{unique_id}@plane.so", username=f"member_{unique_id}")
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
    client = APIClient()
    client.force_authenticate(user=member)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestInitiativesAPI:
    def url(self, workspace, suffix=""):
        return f"/api/workspaces/{workspace.slug}/initiatives/{suffix}"

    def test_create_list_detail_and_project_summary(self, session_client, workspace, create_user):
        project = Project.objects.create(name="Public project", identifier="PUB", workspace=workspace)
        todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog")
        done = State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
        Issue.objects.create(name="Open issue", project=project, workspace=workspace, state=todo)
        Issue.objects.create(name="Done issue", project=project, workspace=workspace, state=done)

        response = session_client.post(self.url(workspace), {"name": "Launch goal"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        initiative_id = response.data["id"]
        assert response.data["status"] == "planned"

        response = session_client.get(self.url(workspace))
        assert response.status_code == status.HTTP_200_OK, response.data
        assert [item["id"] for item in response.data["results"]] == [initiative_id]

        response = session_client.post(
            self.url(workspace, f"{initiative_id}/projects/"), {"project_id": str(project.id)}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert str(response.data["projects"][0]["id"]) == str(project.id)
        assert response.data["projects"][0]["total_issues"] == 2
        assert response.data["projects"][0]["completed_issues"] == 1

        response = session_client.get(self.url(workspace, f"{initiative_id}/"))
        assert response.status_code == status.HTTP_200_OK, response.data
        assert len(response.data["projects"]) == 1

    def test_guest_can_view_but_cannot_mutate(self, session_client, workspace, create_user):
        project = Project.objects.create(name="Guest project", identifier="GST", workspace=workspace)
        initiative = Initiative.objects.create(name="Visible goal", workspace=workspace, created_by=create_user)
        InitiativeProject.objects.create(initiative=initiative, project=project, workspace=workspace)
        guest_client = _guest_client(workspace, project)

        response = guest_client.get(self.url(workspace, f"{initiative.id}/"))
        assert response.status_code == status.HTTP_200_OK, response.data
        assert str(response.data["projects"][0]["id"]) == str(project.id)

        response = guest_client.post(self.url(workspace), {"name": "Guest goal"}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        response = guest_client.patch(self.url(workspace, f"{initiative.id}/"), {"name": "Changed"}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        response = guest_client.delete(self.url(workspace, f"{initiative.id}/"))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_detach_and_delete(self, session_client, workspace, create_user):
        project = Project.objects.create(name="Detach project", identifier="DET", workspace=workspace)
        initiative = Initiative.objects.create(name="Detach goal", workspace=workspace, created_by=create_user)
        InitiativeProject.objects.create(initiative=initiative, project=project, workspace=workspace)

        response = session_client.delete(self.url(workspace, f"{initiative.id}/projects/{project.id}/"))
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Initiative.objects.get(pk=initiative.pk).projects.filter(pk=project.pk).exists()

        response = session_client.delete(self.url(workspace, f"{initiative.id}/"))
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Initiative.objects.filter(pk=initiative.pk).exists()

    def test_cannot_link_project_from_another_workspace(self, session_client, workspace, create_user):
        initiative = Initiative.objects.create(name="Scope goal", workspace=workspace, created_by=create_user)
        other_workspace = Workspace.objects.create(name="Other Workspace", owner=create_user, slug="other-workspace")
        WorkspaceMember.objects.create(workspace=other_workspace, member=create_user, role=20)
        foreign_project = Project.objects.create(name="Foreign project", identifier="FRN", workspace=other_workspace)

        response = session_client.post(
            self.url(workspace, f"{initiative.id}/projects/"), {"project_id": str(foreign_project.id)}, format="json"
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
        assert not InitiativeProject.objects.filter(initiative=initiative, project=foreign_project).exists()

    def test_member_without_project_access_cannot_see_secret_project(self, session_client, workspace, create_user):
        secret_project = Project.objects.create(name="Secret project", identifier="SEC", workspace=workspace, network=0)
        initiative = Initiative.objects.create(name="Confidential goal", workspace=workspace, created_by=create_user)
        InitiativeProject.objects.create(initiative=initiative, project=secret_project, workspace=workspace)
        member_client = _member_client(workspace)

        response = member_client.get(self.url(workspace, f"{initiative.id}/"))
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["projects"] == []

        response = member_client.post(
            self.url(workspace, f"{initiative.id}/projects/"), {"project_id": str(secret_project.id)}, format="json"
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data

    def test_member_cannot_detach_secret_project_they_cannot_see(self, session_client, workspace, create_user):
        secret_project = Project.objects.create(name="Secret project", identifier="SE2", workspace=workspace, network=0)
        initiative = Initiative.objects.create(name="Confidential goal 2", workspace=workspace, created_by=create_user)
        InitiativeProject.objects.create(initiative=initiative, project=secret_project, workspace=workspace)
        member_client = _member_client(workspace)

        response = member_client.delete(self.url(workspace, f"{initiative.id}/projects/{secret_project.id}/"))

        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
        assert InitiativeProject.objects.filter(initiative=initiative, project=secret_project).exists()

    def test_restricted_guest_only_sees_their_own_issues_in_project_summary(
        self, session_client, workspace, create_user
    ):
        project = Project.objects.create(
            name="Restricted guest project",
            identifier="RGP",
            workspace=workspace,
            guest_view_all_features=False,
        )
        todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="backlog")
        Issue.objects.create(name="Someone else's issue", project=project, workspace=workspace, state=todo)
        initiative = Initiative.objects.create(name="Restricted goal", workspace=workspace, created_by=create_user)
        InitiativeProject.objects.create(initiative=initiative, project=project, workspace=workspace)
        guest_client = _guest_client(workspace, project)
        guest = ProjectMember.objects.get(project=project, role=5).member
        # BaseModel.save() nulls created_by unless set this way (no request
        # context in a test to derive it from).
        own_issue = Issue(name="Guest's own issue", project=project, workspace=workspace)
        own_issue.save(created_by_id=guest.id)

        response = guest_client.get(self.url(workspace, f"{initiative.id}/"))

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["projects"][0]["total_issues"] == 1
