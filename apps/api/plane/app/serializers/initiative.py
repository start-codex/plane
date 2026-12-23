# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework import serializers

from plane.db.models import Initiative, Project, WorkspaceMember

from .base import BaseSerializer
from .project import ProjectLiteSerializer


class InitiativeProjectSerializer(ProjectLiteSerializer):
    total_issues = serializers.IntegerField(read_only=True)
    completed_issues = serializers.IntegerField(read_only=True)

    class Meta(ProjectLiteSerializer.Meta):
        fields = ProjectLiteSerializer.Meta.fields + ["total_issues", "completed_issues"]
        read_only_fields = fields


class InitiativeCreateUpdateSerializer(BaseSerializer):
    class Meta:
        model = Initiative
        fields = ["name", "description", "lead", "start_date", "end_date", "status"]

    def validate(self, data):
        start_date = data.get("start_date")
        end_date = data.get("end_date")
        if start_date and end_date and start_date > end_date:
            raise serializers.ValidationError({"end_date": "End date cannot precede start date."})

        lead = data.get("lead")
        if lead and not WorkspaceMember.objects.filter(
            workspace_id=self.context["workspace_id"], member=lead, is_active=True
        ).exists():
            raise serializers.ValidationError({"lead": "The provided user is not a member of this workspace."})

        return data


class InitiativeSerializer(BaseSerializer):
    projects = serializers.SerializerMethodField()

    class Meta:
        model = Initiative
        fields = [
            "id",
            "workspace",
            "name",
            "description",
            "lead",
            "start_date",
            "end_date",
            "status",
            "projects",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "deleted_at",
        ]
        read_only_fields = [
            "id",
            "workspace",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "deleted_at",
            "projects",
        ]

    def get_projects(self, instance):
        projects = getattr(instance, "_initiative_projects", None)
        if projects is None:
            projects = instance.projects.all()
        return InitiativeProjectSerializer(projects, many=True, context=self.context).data


class InitiativeProjectRequestSerializer(serializers.Serializer):
    project_id = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all(), source="project")
