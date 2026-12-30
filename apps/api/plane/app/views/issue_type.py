# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import transaction
from django.db.models import Exists, OuterRef
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import IssueTypeSerializer
from plane.app.views.base import BaseViewSet
from plane.db.models import IssueType, ProjectIssueType


class IssueTypeViewSet(BaseViewSet):
    model = IssueType
    serializer_class = IssueTypeSerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(
                workspace__slug=self.kwargs.get("slug"),
                project_issue_types__project_id=self.kwargs.get("project_id"),
                project_issue_types__deleted_at__isnull=True,
                is_active=True,
            )
            .annotate(
                project_is_default=Exists(
                    ProjectIssueType.objects.filter(
                        issue_type_id=OuterRef("pk"),
                        project_id=self.kwargs.get("project_id"),
                        deleted_at__isnull=True,
                        is_default=True,
                    )
                )
            )
            .distinct()
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def list(self, request, slug, project_id):
        queryset = self.get_queryset()
        if request.query_params.get("is_epic") == "true":
            queryset = queryset.filter(is_epic=True)
        return Response(IssueTypeSerializer(queryset, many=True).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def retrieve(self, request, slug, project_id, pk=None):
        return super().retrieve(request, slug=slug, project_id=project_id, pk=pk)

    @allow_permission([ROLE.ADMIN])
    def set_default(self, request, slug, project_id, pk=None):
        with transaction.atomic():
            project_issue_type = (
                ProjectIssueType.objects.filter(issue_type_id=pk, project_id=project_id, deleted_at__isnull=True)
                .select_for_update()
                .first()
            )
            if project_issue_type is None:
                return Response(
                    {"error": "Work item type not found for this project."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            ProjectIssueType.objects.filter(project_id=project_id, deleted_at__isnull=True).exclude(
                pk=project_issue_type.pk
            ).update(is_default=False)
            if not project_issue_type.is_default:
                project_issue_type.is_default = True
                project_issue_type.save(update_fields=["is_default"])
        issue_type = self.get_queryset().get(pk=pk)
        return Response(IssueTypeSerializer(issue_type).data)
