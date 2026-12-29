# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import IssueType, Project, ProjectIssueType, ProjectMember


def _issue_types_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issue-types/"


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
