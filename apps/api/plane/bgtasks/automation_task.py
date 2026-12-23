# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import logging

from celery import shared_task
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import Issue, IssueAssignee, IssueLabel, Label, ProjectAutomation, ProjectMember

logger = logging.getLogger("plane.worker")


@shared_task
def evaluate_project_automations(issue_id, project_id, old_state_group, new_state_group, actor_id):
    if old_state_group == new_state_group:
        return

    issue = Issue.objects.filter(pk=issue_id, project_id=project_id).first()
    if issue is None:
        return

    label_ids = list(IssueLabel.objects.filter(issue_id=issue_id).values_list("label_id", flat=True))
    assignee_ids = list(IssueAssignee.objects.filter(issue_id=issue_id).values_list("assignee_id", flat=True))

    automations = ProjectAutomation.objects.filter(
        project_id=project_id,
        is_active=True,
        trigger_type=ProjectAutomation.ISSUE_STATE_GROUP_CHANGED,
    )
    for automation in automations:
        if automation.trigger_config.get("to_state_group") != new_state_group:
            continue

        for action in automation.actions:
            action_type = action.get("type")
            action_id = action.get("label_id") if action_type == "assign_label" else action.get("assignee_id")
            if not action_id:
                continue

            if action_type == "assign_label":
                if action_id in {str(label_id) for label_id in label_ids}:
                    continue
                if not Label.objects.filter(id=action_id, project_id=project_id).exists():
                    logger.warning(
                        "evaluate_project_automations: skipping assign_label, label no longer exists in "
                        "project (automation_id=%s, project_id=%s, issue_id=%s, label_id=%s)",
                        automation.id,
                        project_id,
                        issue_id,
                        action_id,
                    )
                    continue
                IssueLabel.objects.create(
                    issue_id=issue_id,
                    label_id=action_id,
                    project_id=project_id,
                    workspace_id=issue.workspace_id,
                    created_by_id=actor_id,
                    updated_by_id=actor_id,
                )
                current_ids = [str(label_id) for label_id in label_ids]
                next_ids = current_ids + [str(action_id)]
                label_ids.append(action_id)
                requested_data = {"label_ids": next_ids}
                current_instance = {"label_ids": current_ids}
            elif action_type == "assign_to":
                if action_id in {str(assignee_id) for assignee_id in assignee_ids}:
                    continue
                if not ProjectMember.objects.filter(
                    project_id=project_id, member_id=action_id, role__gte=15, is_active=True
                ).exists():
                    logger.warning(
                        "evaluate_project_automations: skipping assign_to, assignee is no longer an active "
                        "project member (automation_id=%s, project_id=%s, issue_id=%s, assignee_id=%s)",
                        automation.id,
                        project_id,
                        issue_id,
                        action_id,
                    )
                    continue
                IssueAssignee.objects.create(
                    issue_id=issue_id,
                    assignee_id=action_id,
                    project_id=project_id,
                    workspace_id=issue.workspace_id,
                    created_by_id=actor_id,
                    updated_by_id=actor_id,
                )
                current_ids = [str(assignee_id) for assignee_id in assignee_ids]
                next_ids = current_ids + [str(action_id)]
                assignee_ids.append(action_id)
                requested_data = {"assignee_ids": next_ids}
                current_instance = {"assignee_ids": current_ids}
            else:
                continue

            issue_activity.delay(
                type="issue.activity.updated",
                requested_data=json.dumps(requested_data, cls=DjangoJSONEncoder),
                actor_id=str(actor_id),
                issue_id=str(issue_id),
                project_id=str(project_id),
                current_instance=json.dumps(current_instance, cls=DjangoJSONEncoder),
                epoch=int(timezone.now().timestamp()),
                notification=True,
            )
