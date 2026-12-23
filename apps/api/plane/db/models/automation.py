# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import models

from .project import ProjectBaseModel


class ProjectAutomation(ProjectBaseModel):
    """A small, project-scoped trigger/action rule."""

    ISSUE_STATE_GROUP_CHANGED = "issue_state_group_changed"
    TRIGGER_TYPE_CHOICES = ((ISSUE_STATE_GROUP_CHANGED, "Issue state group changed"),)

    name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    trigger_type = models.CharField(max_length=64, choices=TRIGGER_TYPE_CHOICES)
    trigger_config = models.JSONField(default=dict)
    actions = models.JSONField(default=list)

    class Meta:
        verbose_name = "Project Automation"
        verbose_name_plural = "Project Automations"
        db_table = "project_automations"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} <{self.project.name}>"
