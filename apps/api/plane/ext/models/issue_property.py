# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from plane.db.models import BaseModel


def _exactly_one_typed_value():
    """One non-null typed column per value row. NULL means unset, so boolean false and numeric zero still count."""
    fields = (
        "value_text",
        "value_number",
        "value_date",
        "value_boolean",
        "value_option",
        "value_member",
    )
    clauses = []
    for field in fields:
        clause = Q(**{f"{field}__isnull": False})
        for other in fields:
            if other != field:
                clause &= Q(**{f"{other}__isnull": True})
        clauses.append(clause)
    condition = clauses[0]
    for clause in clauses[1:]:
        condition |= clause
    return condition


class IssueProperty(BaseModel):
    """Typed custom field owned by a work item type.

    ``property_type`` is fixed after create. ``multi_select`` and ``member`` hold
    many values; every other type holds one. Options exist only for the select types.
    """

    class PropertyType(models.TextChoices):
        TEXT = "text", "Text"
        NUMBER = "number", "Number"
        DATE = "date", "Date"
        BOOLEAN = "boolean", "Boolean"
        SELECT = "select", "Select"
        MULTI_SELECT = "multi_select", "Multi select"
        MEMBER = "member", "Member"

    OPTION_TYPES = frozenset({PropertyType.SELECT, PropertyType.MULTI_SELECT})
    MULTI_VALUE_TYPES = frozenset({PropertyType.MULTI_SELECT, PropertyType.MEMBER})

    issue_type = models.ForeignKey(
        "db.IssueType",
        on_delete=models.CASCADE,
        related_name="ext_issue_properties",
    )
    name = models.CharField(max_length=255)
    property_type = models.CharField(max_length=32, choices=PropertyType.choices)
    is_required = models.BooleanField(default=False)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "Issue Property"
        verbose_name_plural = "Issue Properties"
        db_table = "ext_issue_properties"
        ordering = ("sort_order", "name")
        unique_together = ["issue_type", "name", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["issue_type", "name"],
                condition=Q(deleted_at__isnull=True),
                name="ext_issue_prop_name_alive",
            )
        ]

    def __str__(self):
        return f"{self.name} <{self.property_type}>"

    @property
    def is_multi(self):
        return self.property_type in self.MULTI_VALUE_TYPES

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        touches_type = update_fields is None or "property_type" in update_fields
        if touches_type and self.pk and not self._state.adding:
            current = (
                IssueProperty.all_objects.filter(pk=self.pk).values_list("property_type", flat=True).first()
            )
            if current is not None and current != self.property_type:
                raise ValidationError({"property_type": "property_type cannot be changed."})
        super().save(*args, **kwargs)


class IssuePropertyOption(BaseModel):
    property = models.ForeignKey(IssueProperty, on_delete=models.CASCADE, related_name="options")
    name = models.CharField(max_length=255)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "Issue Property Option"
        verbose_name_plural = "Issue Property Options"
        db_table = "ext_issue_property_options"
        ordering = ("sort_order", "name")
        unique_together = ["property", "name", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["property", "name"],
                condition=Q(deleted_at__isnull=True),
                name="ext_issue_prop_opt_name_alive",
            )
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if "property" in self._state.fields_cache:
            property_type = self.property.property_type
        else:
            property_type = (
                IssueProperty.objects.filter(pk=self.property_id).values_list("property_type", flat=True).first()
            )
        if property_type not in IssueProperty.OPTION_TYPES:
            raise ValidationError("Options are only allowed on select and multi_select properties.")
        super().save(*args, **kwargs)


class IssuePropertyValue(BaseModel):
    """One stored value. Scalar types use a single row; multi types use one row per option or member."""

    property = models.ForeignKey(IssueProperty, on_delete=models.CASCADE, related_name="values")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="ext_property_values")
    value_text = models.TextField(null=True, blank=True)
    value_number = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    value_date = models.DateField(null=True, blank=True)
    value_boolean = models.BooleanField(null=True, blank=True)
    value_option = models.ForeignKey(
        IssuePropertyOption,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="ext_property_values",
    )
    value_member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="ext_issue_property_member_values",
    )

    class Meta:
        verbose_name = "Issue Property Value"
        verbose_name_plural = "Issue Property Values"
        db_table = "ext_issue_property_values"
        ordering = ("created_at",)
        constraints = [
            models.CheckConstraint(
                condition=_exactly_one_typed_value(),
                name="ext_prop_val_one_column",
            ),
            models.UniqueConstraint(
                fields=["property", "issue"],
                condition=Q(deleted_at__isnull=True, value_option__isnull=True, value_member__isnull=True),
                name="ext_prop_val_scalar_alive",
            ),
            models.UniqueConstraint(
                fields=["property", "issue", "value_option"],
                condition=Q(deleted_at__isnull=True, value_option__isnull=False),
                name="ext_prop_val_option_alive",
            ),
            models.UniqueConstraint(
                fields=["property", "issue", "value_member"],
                condition=Q(deleted_at__isnull=True, value_member__isnull=False),
                name="ext_prop_val_member_alive",
            ),
        ]

    def __str__(self):
        return f"{self.property_id} {self.issue_id}"
