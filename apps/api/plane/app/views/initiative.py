# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db.models import F, Func, OuterRef, Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import (
    InitiativeCreateUpdateSerializer,
    InitiativeProjectRequestSerializer,
    InitiativeSerializer,
)
from plane.app.views.base import BaseViewSet
from plane.db.models import Initiative, InitiativeProject, Issue, Project, ProjectMember, WorkspaceMember


def visible_projects(user, slug):
    # Mirrors ProjectViewSet.list()'s visibility rules (project/base.py): GUESTs only see
    # projects they're a member of, MEMBERs additionally see Public projects, and ADMINs
    # fall through with no restriction, seeing every project in the workspace.
    projects = Project.objects.filter(workspace__slug=slug)

    if WorkspaceMember.objects.filter(
        member=user, workspace__slug=slug, is_active=True, role=ROLE.GUEST.value
    ).exists():
        projects = projects.filter(project_projectmember__member=user, project_projectmember__is_active=True)

    if WorkspaceMember.objects.filter(
        member=user, workspace__slug=slug, is_active=True, role=ROLE.MEMBER.value
    ).exists():
        projects = projects.filter(
            Q(project_projectmember__member=user, project_projectmember__is_active=True) | Q(network=2)
        )

    return projects.distinct()


def initiative_projects_queryset(user, slug):
    # In a project where the caller is a guest without guest_view_all_features,
    # count only their own work items — mirrors ProjectStatsEndpoint
    # (analytic/base.py), which these counts are otherwise a duplicate of.
    restricted_project_ids = ProjectMember.objects.filter(
        member=user, is_active=True, role=ROLE.GUEST.value, project__guest_view_all_features=False
    ).values("project_id")
    hidden_from_guest = Q(project_id__in=restricted_project_ids) & ~Q(created_by=user)

    return visible_projects(user, slug).annotate(
        total_issues=(
            Issue.issue_objects.filter(project_id=OuterRef("pk"))
            .exclude(hidden_from_guest)
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        ),
        completed_issues=(
            Issue.issue_objects.filter(project_id=OuterRef("pk"), state__group="completed")
            .exclude(hidden_from_guest)
            .order_by()
            .annotate(count=Func(F("id"), function="Count"))
            .values("count")
        ),
    )


def initiative_queryset(request, slug):
    return (
        Initiative.objects.filter(workspace__slug=slug)
        .select_related("workspace", "lead", "created_by", "updated_by")
        .prefetch_related(
            Prefetch(
                "projects",
                queryset=initiative_projects_queryset(request.user, slug),
                to_attr="_initiative_projects",
            )
        )
        .order_by("-created_at")
    )


class InitiativeViewSet(BaseViewSet):
    serializer_class = InitiativeSerializer
    model = Initiative
    use_read_replica = True

    def get_queryset(self):
        return initiative_queryset(self.request, self.kwargs.get("slug"))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def list(self, request, slug):
        return self.paginate(
            request=request,
            queryset=self.get_queryset(),
            on_results=lambda initiatives: InitiativeSerializer(initiatives, many=True).data,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def retrieve(self, request, slug, pk=None):
        return Response(InitiativeSerializer(self.get_object()).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def create(self, request, slug):
        workspace_member = get_object_or_404(
            WorkspaceMember, workspace__slug=slug, member=request.user, is_active=True
        )
        workspace = workspace_member.workspace
        serializer = InitiativeCreateUpdateSerializer(data=request.data, context={"workspace_id": workspace.id})
        serializer.is_valid(raise_exception=True)
        initiative = serializer.save(workspace=workspace)
        initiative = self.get_queryset().get(pk=initiative.pk)
        return Response(InitiativeSerializer(initiative).data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def partial_update(self, request, slug, pk=None):
        initiative = self.get_object()
        serializer = InitiativeCreateUpdateSerializer(
            initiative,
            data=request.data,
            context={"workspace_id": initiative.workspace_id},
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(InitiativeSerializer(self.get_queryset().get(pk=initiative.pk)).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def update(self, request, slug, pk=None):
        return self.partial_update(request, slug, pk)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def destroy(self, request, slug, pk=None):
        self.get_object().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InitiativeProjectViewSet(BaseViewSet):
    serializer_class = InitiativeProjectRequestSerializer
    model = InitiativeProject
    use_read_replica = True

    def get_queryset(self):
        return InitiativeProject.objects.filter(initiative__workspace__slug=self.kwargs.get("slug"))

    def get_initiative(self):
        return get_object_or_404(initiative_queryset(self.request, self.kwargs.get("slug")), pk=self.kwargs.get("pk"))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def list(self, request, slug, pk=None):
        return Response(InitiativeSerializer(self.get_initiative()).data["projects"])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def create(self, request, slug, pk=None):
        initiative = self.get_initiative()
        serializer = InitiativeProjectRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = visible_projects(request.user, slug).filter(pk=serializer.validated_data["project"].pk).first()
        if not project:
            return Response({"detail": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

        InitiativeProject.objects.get_or_create(
            initiative=initiative,
            project=project,
            workspace=initiative.workspace,
            defaults={"created_by": request.user, "updated_by": request.user},
        )
        return Response(InitiativeSerializer(initiative_queryset(request, slug).get(pk=initiative.pk)).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def destroy(self, request, slug, pk=None, project_id=None):
        initiative = get_object_or_404(Initiative, pk=pk, workspace__slug=slug)
        # Same visibility gate as create(): a member can't unlink a project they
        # can't see (e.g. a private project they're not on), which would
        # otherwise also let them probe project_id existence via 404 vs 204.
        project = get_object_or_404(visible_projects(request.user, slug), pk=project_id)
        bridge = get_object_or_404(InitiativeProject, initiative=initiative, project=project)
        # Hard delete, not soft: Django's M2M manager (`initiative.projects`) joins straight
        # through the `InitiativeProject` table and ignores its SoftDeletionManager, so a
        # soft-deleted bridge row would still show up as a linked project everywhere `.projects`
        # is read (confirmed by test_detach_and_delete).
        bridge.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)
