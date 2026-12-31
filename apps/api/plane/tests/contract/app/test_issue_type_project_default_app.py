# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import IssueType, Project, ProjectIssueType, ProjectMember, WorkspaceMember
from plane.tests.factories import UserFactory


def _issue_types_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issue-types/"


def _set_default_url(slug, project_id, issue_type_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issue-types/{issue_type_id}/set-default/"


@pytest.mark.contract
class TestIssueTypeProjectDefault:
    @pytest.mark.django_db
    def test_is_default_is_scoped_to_the_requested_project(self, session_client, workspace, create_user):
        project_one = Project.objects.create(
            name="First Project", identifier=f"P1{uuid4().hex[:4]}", workspace=workspace
        )
        project_two = Project.objects.create(
            name="Second Project", identifier=f"P2{uuid4().hex[:4]}", workspace=workspace
        )
        ProjectMember.objects.create(project=project_one, member=create_user, workspace=workspace, role=20)
        ProjectMember.objects.create(project=project_two, member=create_user, workspace=workspace, role=20)

        issue_type = IssueType.objects.create(workspace=workspace, name="Story", is_default=False)
        ProjectIssueType.objects.create(
            project=project_one, issue_type=issue_type, workspace=workspace, is_default=True
        )
        ProjectIssueType.objects.create(
            project=project_two, issue_type=issue_type, workspace=workspace, is_default=False
        )

        first_response = session_client.get(_issue_types_url(workspace.slug, project_one.id))
        second_response = session_client.get(_issue_types_url(workspace.slug, project_two.id))

        assert first_response.status_code == status.HTTP_200_OK, first_response.data
        assert second_response.status_code == status.HTTP_200_OK, second_response.data

        first_type = next(row for row in first_response.data if str(row["id"]) == str(issue_type.id))
        second_type = next(row for row in second_response.data if str(row["id"]) == str(issue_type.id))
        assert first_type["is_default"] is True
        assert second_type["is_default"] is False

    @pytest.mark.django_db
    def test_project_admin_can_change_the_default_work_item_type(self, session_client, workspace, create_user):
        project = Project.objects.create(
            name="Default Project", identifier=f"DEF{uuid4().hex[:4]}", workspace=workspace
        )
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)

        old_default = IssueType.objects.create(workspace=workspace, name="Task", is_default=False)
        new_default = IssueType.objects.create(workspace=workspace, name="Bug", is_default=False)
        ProjectIssueType.objects.create(project=project, issue_type=old_default, workspace=workspace, is_default=True)
        new_default_link = ProjectIssueType.objects.create(
            project=project, issue_type=new_default, workspace=workspace, is_default=False
        )

        response = session_client.post(_set_default_url(workspace.slug, project.id, new_default.id))

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["is_default"] is True
        new_default_link.refresh_from_db()
        assert new_default_link.is_default is True
        old_default_link = ProjectIssueType.objects.get(project=project, issue_type=old_default)
        assert old_default_link.is_default is False

    @pytest.mark.django_db
    def test_setting_default_in_one_project_does_not_affect_another(self, session_client, workspace, create_user):
        project_one = Project.objects.create(
            name="First Project", identifier=f"P1{uuid4().hex[:4]}", workspace=workspace
        )
        project_two = Project.objects.create(
            name="Second Project", identifier=f"P2{uuid4().hex[:4]}", workspace=workspace
        )
        ProjectMember.objects.create(project=project_one, member=create_user, workspace=workspace, role=20)
        ProjectMember.objects.create(project=project_two, member=create_user, workspace=workspace, role=20)

        issue_type = IssueType.objects.create(workspace=workspace, name="Story", is_default=False)
        link_one = ProjectIssueType.objects.create(
            project=project_one, issue_type=issue_type, workspace=workspace, is_default=False
        )
        link_two = ProjectIssueType.objects.create(
            project=project_two, issue_type=issue_type, workspace=workspace, is_default=True
        )

        response = session_client.post(_set_default_url(workspace.slug, project_one.id, issue_type.id))

        assert response.status_code == status.HTTP_200_OK, response.data
        link_one.refresh_from_db()
        link_two.refresh_from_db()
        assert link_one.is_default is True
        assert link_two.is_default is True

    @pytest.mark.django_db
    def test_non_admin_cannot_change_the_default_work_item_type(self, workspace, create_user):
        project = Project.objects.create(name="Member Project", identifier=f"MEM{uuid4().hex[:4]}", workspace=workspace)
        issue_type = IssueType.objects.create(workspace=workspace, name="Task", is_default=False)
        ProjectIssueType.objects.create(project=project, issue_type=issue_type, workspace=workspace, is_default=False)

        member_user = UserFactory()
        WorkspaceMember.objects.create(workspace=workspace, member=member_user, role=15)
        ProjectMember.objects.create(project=project, member=member_user, workspace=workspace, role=15)
        member_client = APIClient()
        member_client.force_authenticate(user=member_user)

        response = member_client.post(_set_default_url(workspace.slug, project.id, issue_type.id))

        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
        link = ProjectIssueType.objects.get(project=project, issue_type=issue_type)
        assert link.is_default is False

    @pytest.mark.django_db
    def test_set_default_404s_for_a_type_not_linked_to_the_project(self, session_client, workspace, create_user):
        project = Project.objects.create(
            name="Unlinked Project", identifier=f"UNL{uuid4().hex[:4]}", workspace=workspace
        )
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
        other_project = Project.objects.create(
            name="Other Project", identifier=f"OTH{uuid4().hex[:4]}", workspace=workspace
        )
        issue_type = IssueType.objects.create(workspace=workspace, name="Epic", is_default=False)
        ProjectIssueType.objects.create(
            project=other_project, issue_type=issue_type, workspace=workspace, is_default=False
        )

        response = session_client.post(_set_default_url(workspace.slug, project.id, issue_type.id))

        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
