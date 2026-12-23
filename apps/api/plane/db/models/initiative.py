# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.conf import settings
from django.db import models

from .base import BaseModel


class InitiativeStatus(models.TextChoices):
    PLANNED = "planned", "Planned"
    IN_PROGRESS = "in-progress", "In Progress"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class Initiative(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="workspace_initiatives")
    name = models.CharField(max_length=255, verbose_name="Initiative Name")
    description = models.TextField(verbose_name="Initiative Description", blank=True)
    lead = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="initiative_leads",
        null=True,
        blank=True,
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        choices=InitiativeStatus.choices,
        default=InitiativeStatus.PLANNED,
        max_length=20,
    )
    projects = models.ManyToManyField(
        "db.Project",
        blank=True,
        related_name="initiatives",
        through="InitiativeProject",
        through_fields=("initiative", "project"),
    )

    class Meta:
        unique_together = ["name", "workspace", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "workspace"],
                condition=models.Q(deleted_at__isnull=True),
                name="initiative_unique_name_workspace_when_deleted_at_null",
            )
        ]
        verbose_name = "Initiative"
        verbose_name_plural = "Initiatives"
        db_table = "initiatives"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} <{self.workspace.name}>"


class InitiativeProject(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="initiative_projects")
    initiative = models.ForeignKey(Initiative, on_delete=models.CASCADE, related_name="initiative_projects")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="initiative_projects")

    class Meta:
        unique_together = ["initiative", "project", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["initiative", "project"],
                condition=models.Q(deleted_at__isnull=True),
                name="initiative_project_unique_initiative_project_when_deleted_at_null",
            )
        ]
        verbose_name = "Initiative Project"
        verbose_name_plural = "Initiative Projects"
        db_table = "initiative_projects"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.initiative.name} {self.project.name}"
