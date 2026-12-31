# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

from django.conf import settings
from django.db import models, transaction

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


class AppInstallation(models.Model):
    app_installation_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey("ext.Application", on_delete=models.CASCADE)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE)
    bot_user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    installed_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["application", "workspace"], name="unique_app_workspace_installation")
        ]

    @classmethod
    @transaction.atomic
    def install(cls, application, workspace, admin):
        # Serialize concurrent approvals before provisioning the member.
        application = type(application).objects.select_for_update().get(pk=application.pk)
        existing = cls.objects.filter(application=application, workspace=workspace).first()
        if existing:
            return existing
        username = f"app-{uuid.uuid4().hex}"
        bot = User(
            username=username,
            email=f"{username}@bots.invalid",
            display_name=application.name,
            is_bot=True,
            bot_type="app_bot",
        )
        bot.set_unusable_password()
        bot.save()
        WorkspaceMember.objects.create(workspace=workspace, member=bot, role=15)
        # A workspace membership alone doesn't let the bot read or write issues: the public API's
        # ProjectEntityPermission requires an active ProjectMember row per project. Grant it only
        # where the installing admin already has active project access themselves -- never every
        # project in the workspace, which would hand the bot a Secret project the admin can't even
        # see, with no project list ever shown on the consent screen.
        installer_project_ids = ProjectMember.objects.filter(
            project__workspace=workspace, member=admin, is_active=True
        ).values_list("project_id", flat=True)
        for project in Project.objects.filter(workspace=workspace, pk__in=installer_project_ids):
            ProjectMember.objects.create(project=project, member=bot, role=15)
        return cls.objects.create(application=application, workspace=workspace, bot_user=bot, installed_by=admin)
