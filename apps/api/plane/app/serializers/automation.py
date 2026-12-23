# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import UUID

from rest_framework import serializers

from plane.db.models import Label, ProjectAutomation, ProjectMember, StateGroup


class ProjectAutomationSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(source="project.id", read_only=True)
    workspace_id = serializers.UUIDField(source="workspace.id", read_only=True)

    class Meta:
        model = ProjectAutomation
        fields = [
            "id",
            "project_id",
            "workspace_id",
            "name",
            "is_active",
            "trigger_type",
            "trigger_config",
            "actions",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project_id", "workspace_id", "created_at", "updated_at"]

    def get_project_id(self):
        return self.context.get("project_id") or getattr(self.instance, "project_id", None)

    def validate_trigger_config(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("trigger_config must be an object")

        to_state_group = value.get("to_state_group")
        allowed_groups = {
            StateGroup.BACKLOG.value,
            StateGroup.UNSTARTED.value,
            StateGroup.STARTED.value,
            StateGroup.COMPLETED.value,
            StateGroup.CANCELLED.value,
        }
        if to_state_group not in allowed_groups:
            raise serializers.ValidationError("to_state_group must be a valid non-triage state group")
        return value

    def validate_actions(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("actions must be a list")

        project_id = self.get_project_id()
        valid_actions = {"assign_label": "label_id", "assign_to": "assignee_id"}
        errors = []
        for index, action in enumerate(value):
            if not isinstance(action, dict):
                errors.append({index: "Each action must be an object"})
                continue

            action_type = action.get("type")
            id_key = valid_actions.get(action_type)
            if id_key is None:
                errors.append({index: "type must be assign_label or assign_to"})
                continue

            action_id = action.get(id_key)
            try:
                action_uuid = UUID(str(action_id))
            except (AttributeError, TypeError, ValueError):
                errors.append({index: f"{id_key} must be a valid UUID"})
                continue

            if action_type == "assign_label":
                exists = Label.objects.filter(id=action_uuid, project_id=project_id).exists()
            else:
                exists = ProjectMember.objects.filter(
                    project_id=project_id,
                    member_id=action_uuid,
                    role__gte=15,
                    is_active=True,
                ).exists()
            if not exists:
                errors.append({index: f"{id_key} must belong to the project"})

        if errors:
            raise serializers.ValidationError(errors)
        return value

    def validate(self, attrs):
        trigger_type = attrs.get("trigger_type", getattr(self.instance, "trigger_type", None))
        if trigger_type != ProjectAutomation.ISSUE_STATE_GROUP_CHANGED:
            raise serializers.ValidationError({"trigger_type": "Unsupported trigger type"})

        trigger_config = attrs.get("trigger_config", getattr(self.instance, "trigger_config", None))
        self.validate_trigger_config(trigger_config)
        return attrs
