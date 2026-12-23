# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.issue_activities_task import issue_activity
from plane.bgtasks.automation_task import evaluate_project_automations
from plane.db.models import Issue, IssueActivity, Label, Project, ProjectAutomation, ProjectMember, State, User


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def automation_setup(workspace, create_user):
    project = Project.objects.create(
        name="Automation project",
        identifier="AUTO",
        workspace=workspace,
        created_by=create_user,
    )
    ProjectMember.objects.create(
        project=project,
        workspace=workspace,
        member=create_user,
        role=20,
        is_active=True,
    )
    old_state = State.objects.create(
        name="Backlog",
        project=project,
        workspace=workspace,
        group="backlog",
        default=True,
    )
    new_state = State.objects.create(
        name="Done",
        project=project,
        workspace=workspace,
        group="completed",
    )
    same_group_state = State.objects.create(
        name="Todo",
        project=project,
        workspace=workspace,
        group="backlog",
    )
    issue = Issue.objects.create(
        name="Automated issue",
        project=project,
        workspace=workspace,
        state=old_state,
        created_by=create_user,
    )
    label = Label.objects.create(name="Ready for QA", project=project, workspace=workspace)
    return project, issue, old_state, new_state, same_group_state, label, create_user


def automation_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/automations/"


def issue_url(workspace, project, issue):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/"


def run_issue_activity(**kwargs):
    return issue_activity.run(**kwargs)


@pytest.mark.contract
@pytest.mark.django_db
def test_admin_can_create_and_member_can_read_automation(session_client, workspace, automation_setup):
    project, _, _, _, _, label, create_user = automation_setup
    payload = {
        "name": "Assign QA on completion",
        "trigger_type": "issue_state_group_changed",
        "trigger_config": {"to_state_group": "completed"},
        "actions": [
            {"type": "assign_label", "label_id": str(label.id)},
            {"type": "assign_to", "assignee_id": str(create_user.id)},
        ],
    }

    response = session_client.post(automation_url(workspace, project), payload, format="json")

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["name"] == payload["name"]

    member = User.objects.create(email="automation-member@example.com", username="automation-member")
    ProjectMember.objects.create(project=project, workspace=workspace, member=member, role=15, is_active=True)
    member_client = APIClient()
    member_client.force_login(member)
    read_response = member_client.get(automation_url(workspace, project))

    assert read_response.status_code == status.HTTP_200_OK
    assert len(read_response.data) == 1


@pytest.mark.contract
@pytest.mark.django_db
def test_member_cannot_create_automation(workspace, automation_setup):
    project, _, _, _, _, label, create_user = automation_setup
    member = User.objects.create(email="automation-member@example.com", username="automation-member")
    ProjectMember.objects.create(project=project, workspace=workspace, member=member, role=15, is_active=True)
    member_client = APIClient()
    member_client.force_login(member)

    response = member_client.post(
        automation_url(workspace, project),
        {
            "name": "Member rule",
            "trigger_type": "issue_state_group_changed",
            "trigger_config": {"to_state_group": "completed"},
            "actions": [{"type": "assign_to", "assignee_id": str(create_user.id)}],
        },
        format="json",
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
def test_issue_state_group_trigger_applies_label_assignee_and_activity(
    session_client, workspace, automation_setup
):
    project, issue, _, new_state, _, label, actor = automation_setup
    ProjectAutomation.objects.create(
        project=project,
        workspace=workspace,
        name="Assign QA on completion",
        trigger_type=ProjectAutomation.ISSUE_STATE_GROUP_CHANGED,
        trigger_config={"to_state_group": "completed"},
        actions=[
            {"type": "assign_label", "label_id": str(label.id)},
            {"type": "assign_to", "assignee_id": str(actor.id)},
        ],
    )

    with (
        patch(
            "plane.app.views.issue.base.evaluate_project_automations.delay",
            side_effect=lambda **kwargs: evaluate_project_automations.run(**kwargs),
        ),
        patch.object(issue_activity, "delay", side_effect=run_issue_activity),
    ):
        response = session_client.patch(
            issue_url(workspace, project, issue), {"state_id": str(new_state.id)}, format="json"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    issue.refresh_from_db()
    assert issue.labels.filter(id=label.id).exists()
    assert issue.assignees.filter(id=actor.id).exists()
    assert IssueActivity.objects.filter(issue=issue, field="labels", new_identifier=label.id).exists()
    assert IssueActivity.objects.filter(issue=issue, field="assignees", new_identifier=actor.id).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_same_state_group_does_not_evaluate_automation(session_client, workspace, automation_setup):
    project, issue, _, _, same_group_state, label, actor = automation_setup
    ProjectAutomation.objects.create(
        project=project,
        workspace=workspace,
        name="Backlog rule",
        trigger_type=ProjectAutomation.ISSUE_STATE_GROUP_CHANGED,
        trigger_config={"to_state_group": "completed"},
        actions=[{"type": "assign_label", "label_id": str(label.id)}],
    )

    with patch("plane.app.views.issue.base.evaluate_project_automations.delay") as evaluate:
        response = session_client.patch(
            issue_url(workspace, project, issue), {"state_id": str(same_group_state.id)}, format="json"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    evaluate.assert_not_called()
    assert not issue.labels.filter(id=label.id).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_automation_skips_deleted_label_and_revoked_assignee_without_crashing(
    session_client, workspace, automation_setup, caplog
):
    project, issue, _, new_state, _, label, _ = automation_setup
    member = User.objects.create(email="automation-assignee@example.com", username="automation-assignee")
    membership = ProjectMember.objects.create(
        project=project, workspace=workspace, member=member, role=15, is_active=True
    )

    automation = ProjectAutomation.objects.create(
        project=project,
        workspace=workspace,
        name="Assign QA on completion",
        trigger_type=ProjectAutomation.ISSUE_STATE_GROUP_CHANGED,
        trigger_config={"to_state_group": "completed"},
        actions=[
            {"type": "assign_label", "label_id": str(label.id)},
            {"type": "assign_to", "assignee_id": str(member.id)},
        ],
    )

    # Simulate drift between rule creation and the rule firing: the label is deleted
    # and the assignee's project membership is revoked.
    label_id = label.id
    label.delete()
    membership.is_active = False
    membership.save()

    with (
        patch(
            "plane.app.views.issue.base.evaluate_project_automations.delay",
            side_effect=lambda **kwargs: evaluate_project_automations.run(**kwargs),
        ),
        patch.object(issue_activity, "delay", side_effect=run_issue_activity),
        caplog.at_level("WARNING", logger="plane.worker"),
    ):
        response = session_client.patch(
            issue_url(workspace, project, issue), {"state_id": str(new_state.id)}, format="json"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    issue.refresh_from_db()
    assert not issue.labels.filter(id=label_id).exists()
    assert not issue.assignees.filter(id=member.id).exists()
    assert str(automation.id) in caplog.text
    assert str(label_id) in caplog.text
    assert str(member.id) in caplog.text


@pytest.mark.contract
@pytest.mark.django_db
def test_inactive_automation_does_not_apply_actions(session_client, workspace, automation_setup):
    project, issue, _, new_state, _, label, actor = automation_setup
    ProjectAutomation.objects.create(
        project=project,
        workspace=workspace,
        name="Inactive rule",
        is_active=False,
        trigger_type=ProjectAutomation.ISSUE_STATE_GROUP_CHANGED,
        trigger_config={"to_state_group": "completed"},
        actions=[{"type": "assign_label", "label_id": str(label.id)}],
    )

    with (
        patch(
            "plane.app.views.issue.base.evaluate_project_automations.delay",
            side_effect=lambda **kwargs: evaluate_project_automations.run(**kwargs),
        ),
        patch.object(issue_activity, "delay", side_effect=run_issue_activity),
    ):
        response = session_client.patch(
            issue_url(workspace, project, issue), {"state_id": str(new_state.id)}, format="json"
        )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not issue.labels.filter(id=label.id).exists()
    assert not issue.assignees.filter(id=actor.id).exists()
