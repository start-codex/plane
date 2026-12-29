# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission, issue_hidden_from_guest
from plane.app.views.base import BaseAPIView, BaseViewSet
from plane.db.models import Issue, IssueType
from plane.ext.models import IssueProperty, IssuePropertyOption, IssuePropertyValue
from plane.ext.property_values import (
    PropertyValueRejected,
    read_issue_property_values,
    replace_issue_property_values,
)
from plane.ext.serializers import IssuePropertySerializer


def _linked_issue_type(slug, project_id, type_id):
    """Issue type visible in this project, or None. The link is ProjectIssueType, not the type's own workspace row."""
    return (
        IssueType.objects.filter(
            pk=type_id,
            workspace__slug=slug,
            project_issue_types__project_id=project_id,
            project_issue_types__deleted_at__isnull=True,
        )
        .distinct()
        .first()
    )


def _issue_in_project(slug, project_id, issue_id):
    return Issue.objects.filter(pk=issue_id, project_id=project_id, workspace__slug=slug).first()


class IssuePropertyViewSet(BaseViewSet):
    serializer_class = IssuePropertySerializer
    model = IssueProperty

    def get_queryset(self):
        return (
            IssueProperty.objects.filter(
                issue_type_id=self.kwargs.get("type_id"),
                issue_type__workspace__slug=self.kwargs.get("slug"),
                issue_type__project_issue_types__project_id=self.kwargs.get("project_id"),
                issue_type__project_issue_types__deleted_at__isnull=True,
            )
            .prefetch_related(
                Prefetch(
                    "options",
                    queryset=IssuePropertyOption.objects.order_by("sort_order", "name", "id"),
                )
            )
            .distinct()
            .order_by("sort_order", "name")
        )

    def _missing_type(self, slug, project_id, type_id):
        if _linked_issue_type(slug, project_id, type_id) is None:
            return Response({"error": "Issue type not found."}, status=status.HTTP_404_NOT_FOUND)
        return None

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def list(self, request, slug, project_id, type_id):
        missing = self._missing_type(slug, project_id, type_id)
        if missing is not None:
            return missing
        return Response(IssuePropertySerializer(self.get_queryset(), many=True).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def retrieve(self, request, slug, project_id, type_id, pk=None):
        missing = self._missing_type(slug, project_id, type_id)
        if missing is not None:
            return missing
        prop = self.get_queryset().filter(pk=pk).first()
        if prop is None:
            return Response({"error": "Property not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(IssuePropertySerializer(prop).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def create(self, request, slug, project_id, type_id):
        issue_type = _linked_issue_type(slug, project_id, type_id)
        if issue_type is None:
            return Response({"error": "Issue type not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = IssuePropertySerializer(data=request.data, context={"issue_type_id": issue_type.id})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            serializer.save(issue_type=issue_type)
        except IntegrityError:
            return Response(
                {"name": "A property with this name already exists for this work item type."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except DjangoValidationError as exc:
            return Response(getattr(exc, "message_dict", {"error": exc.messages}), status=status.HTTP_400_BAD_REQUEST)
        prop = self.get_queryset().get(pk=serializer.instance.pk)
        return Response(IssuePropertySerializer(prop).data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def partial_update(self, request, slug, project_id, type_id, pk=None):
        missing = self._missing_type(slug, project_id, type_id)
        if missing is not None:
            return missing
        prop = self.get_queryset().filter(pk=pk).first()
        if prop is None:
            return Response({"error": "Property not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = IssuePropertySerializer(
            prop,
            data=request.data,
            partial=True,
            context={"issue_type_id": type_id},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            serializer.save()
        except IntegrityError:
            return Response(
                {"name": "A property with this name already exists for this work item type."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except DjangoValidationError as exc:
            return Response(getattr(exc, "message_dict", {"error": exc.messages}), status=status.HTTP_400_BAD_REQUEST)
        prop = self.get_queryset().get(pk=prop.pk)
        return Response(IssuePropertySerializer(prop).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def destroy(self, request, slug, project_id, type_id, pk=None):
        missing = self._missing_type(slug, project_id, type_id)
        if missing is not None:
            return missing
        prop = self.get_queryset().filter(pk=pk).first()
        if prop is None:
            return Response({"error": "Property not found."}, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            IssuePropertyValue.objects.filter(property=prop).delete()
            IssuePropertyOption.objects.filter(property=prop).delete()
            prop.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssuePropertyValueEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        issue = _issue_in_project(slug, project_id, issue_id)
        if issue is None:
            return Response({"error": "Issue not found."}, status=status.HTTP_404_NOT_FOUND)
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(read_issue_property_values(slug, project_id, issue), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        issue = _issue_in_project(slug, project_id, issue_id)
        if issue is None:
            return Response({"error": "Issue not found."}, status=status.HTTP_404_NOT_FOUND)
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response(
                {"error": "You are not allowed to view this issue"},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            bundle = replace_issue_property_values(
                slug=slug,
                project_id=project_id,
                issue_id=issue.id,
                payload=request.data,
                user=request.user,
            )
        except PropertyValueRejected as exc:
            return Response({"error": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        except IntegrityError:
            return Response({"error": "The payload is not valid"}, status=status.HTTP_400_BAD_REQUEST)
        if bundle is None:
            return Response({"error": "Issue not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(bundle, status=status.HTTP_200_OK)
