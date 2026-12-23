# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from plane.app.permissions import ProjectAdminPermission, ProjectMemberPermission
from plane.app.serializers import ProjectAutomationSerializer
from plane.db.models import Project, ProjectAutomation

from .base import BaseAPIView


class ProjectAutomationListCreateAPIEndpoint(BaseAPIView):
    serializer_class = ProjectAutomationSerializer
    model = ProjectAutomation
    permission_classes = [ProjectMemberPermission]

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [ProjectMemberPermission()]
        return [ProjectAdminPermission()]

    def get_queryset(self):
        return ProjectAutomation.objects.filter(
            workspace__slug=self.kwargs.get("slug"),
            project_id=self.kwargs.get("project_id"),
        )

    def get(self, request, slug, project_id):
        serializer = self.serializer_class(self.get_queryset(), many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, slug, project_id):
        project = Project.objects.filter(pk=project_id, workspace__slug=slug, archived_at__isnull=True).first()
        if project is None:
            return Response({"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND)

        serializer = self.serializer_class(data=request.data, context={"project_id": project_id})
        if serializer.is_valid():
            automation = serializer.save(project=project, workspace=project.workspace)
            return Response(self.serializer_class(automation).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class ProjectAutomationDetailAPIEndpoint(ProjectAutomationListCreateAPIEndpoint):
    def get_object(self):
        return self.get_queryset().filter(pk=self.kwargs.get("pk")).first()

    def get(self, request, slug, project_id, pk):
        automation = self.get_object()
        if automation is None:
            return Response({"error": "Automation not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response(self.serializer_class(automation).data, status=status.HTTP_200_OK)

    def patch(self, request, slug, project_id, pk):
        automation = self.get_object()
        if automation is None:
            return Response({"error": "Automation not found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = self.serializer_class(
            automation, data=request.data, partial=True, context={"project_id": project_id}
        )
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, slug, project_id, pk):
        automation = self.get_object()
        if automation is None:
            return Response({"error": "Automation not found"}, status=status.HTTP_404_NOT_FOUND)
        automation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
