# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import math
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.db import transaction

from plane.app.permissions import ROLE
from plane.db.models import Issue, ProjectIssueType, ProjectMember
from plane.ext.models import IssueProperty, IssuePropertyValue


class PropertyValueRejected(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def _parse_uuid(value, message):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        raise PropertyValueRejected(message) from None


def _parse_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise PropertyValueRejected("Number properties accept a numeric value.")
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        raise PropertyValueRejected("Number properties accept a numeric value.")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise PropertyValueRejected("Number properties accept a numeric value.") from None
    if not number.is_finite():
        raise PropertyValueRejected("Number properties accept a numeric value.")
    quantized = number.quantize(Decimal("0.000001"))
    if quantized != number:
        raise PropertyValueRejected("Number properties accept at most 6 decimal places.")
    if len(quantized.as_tuple().digits) > 20:
        raise PropertyValueRejected("Number is out of range.")
    return quantized


def _parse_date(value):
    if not isinstance(value, str):
        raise PropertyValueRejected("Date properties accept an ISO date (YYYY-MM-DD).")
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise PropertyValueRejected("Date properties accept an ISO date (YYYY-MM-DD).") from None


def _number_out(number):
    integral = number.to_integral_value()
    if number == integral:
        return int(integral)
    return float(number)


def _linked_type_id(slug, project_id, issue):
    if issue.type_id is None:
        return None
    linked = ProjectIssueType.objects.filter(
        project_id=project_id,
        issue_type_id=issue.type_id,
        workspace__slug=slug,
        deleted_at__isnull=True,
    ).exists()
    return issue.type_id if linked else None


def _active_member_ids(slug, project_id, member_ids):
    # Same membership rule Issue assignees use: active project members at member rank or above.
    return set(
        ProjectMember.objects.filter(
            project_id=project_id,
            workspace__slug=slug,
            is_active=True,
            role__gte=ROLE.MEMBER.value,
            member_id__in=member_ids,
        ).values_list("member_id", flat=True)
    )


def _require_list(raw_values):
    if not isinstance(raw_values, list):
        raise PropertyValueRejected("Values must be a list.")
    return raw_values


def _scalar_row(prop, issue, raw, created_by):
    if prop.property_type == IssueProperty.PropertyType.TEXT:
        if not isinstance(raw, str):
            raise PropertyValueRejected("Text properties accept a string.")
        return IssuePropertyValue(property=prop, issue=issue, value_text=raw, created_by=created_by)
    if prop.property_type == IssueProperty.PropertyType.NUMBER:
        return IssuePropertyValue(
            property=prop, issue=issue, value_number=_parse_number(raw), created_by=created_by
        )
    if prop.property_type == IssueProperty.PropertyType.DATE:
        return IssuePropertyValue(property=prop, issue=issue, value_date=_parse_date(raw), created_by=created_by)
    if prop.property_type == IssueProperty.PropertyType.BOOLEAN:
        if not isinstance(raw, bool):
            raise PropertyValueRejected("Boolean properties accept true or false.")
        return IssuePropertyValue(property=prop, issue=issue, value_boolean=raw, created_by=created_by)
    raise PropertyValueRejected("This property does not accept that value.")


def _option_ids(prop, raw_values):
    allowed = {option.id: option for option in prop.options.all()}
    chosen = []
    seen = set()
    for raw in raw_values:
        option_id = _parse_uuid(raw, "Invalid option id.")
        if option_id in seen:
            raise PropertyValueRejected("This property contains duplicate values.")
        if option_id not in allowed:
            raise PropertyValueRejected("Option does not belong to this property.")
        seen.add(option_id)
        chosen.append(allowed[option_id])
    return chosen


def read_issue_property_values(slug, project_id, issue):
    type_id = _linked_type_id(slug, project_id, issue)
    if type_id is None:
        return {}

    rows = (
        IssuePropertyValue.objects.filter(
            issue=issue,
            property__issue_type_id=type_id,
            property__deleted_at__isnull=True,
        )
        .select_related("property", "value_option")
        .order_by(
            "property__sort_order",
            "property__name",
            "value_option__sort_order",
            "value_option__name",
            "value_member_id",
        )
    )
    grouped = {}
    for row in rows:
        key = str(row.property_id)
        grouped.setdefault(key, [])
        if row.value_text is not None:
            grouped[key].append(row.value_text)
        elif row.value_number is not None:
            grouped[key].append(_number_out(row.value_number))
        elif row.value_date is not None:
            grouped[key].append(row.value_date.isoformat())
        elif row.value_boolean is not None:
            grouped[key].append(row.value_boolean)
        elif row.value_option_id is not None:
            grouped[key].append(str(row.value_option_id))
        elif row.value_member_id is not None:
            grouped[key].append(str(row.value_member_id))
    return grouped


def replace_issue_property_values(*, slug, project_id, issue_id, payload, user):
    """Replace values for the properties present in ``payload``. Other properties stay as they are."""
    if not isinstance(payload, dict):
        raise PropertyValueRejected("Expected an object mapping property ids to lists of values.")

    property_ids = [_parse_uuid(key, "Invalid property id.") for key in payload]
    if len(property_ids) != len(set(property_ids)):
        raise PropertyValueRejected("Invalid property id.")

    created_by = user if getattr(user, "is_authenticated", False) else None

    with transaction.atomic():
        issue = (
            Issue.objects.select_for_update()
            .filter(pk=issue_id, project_id=project_id, workspace__slug=slug)
            .first()
        )
        if issue is None:
            return None

        if not property_ids:
            return read_issue_property_values(slug, project_id, issue)

        type_id = _linked_type_id(slug, project_id, issue)
        properties = {
            prop.id: prop
            for prop in IssueProperty.objects.filter(id__in=property_ids, issue_type_id=type_id).prefetch_related(
                "options"
            )
        }
        if type_id is None or len(properties) != len(property_ids):
            raise PropertyValueRejected("One or more properties are not available on this work item.")

        # A required property not present in this payload is left untouched (per this function's
        # own contract), but it still needs a value from an earlier request. Mirrors missingRequired()
        # in apps/web/components/issues/custom-properties/values.ts, server-side.
        required_ids = set(
            IssueProperty.objects.filter(issue_type_id=type_id, is_required=True).values_list("id", flat=True)
        )
        untouched_required_ids = required_ids - set(properties.keys())
        if untouched_required_ids:
            covered_ids = set(
                IssuePropertyValue.objects.filter(
                    issue=issue, property_id__in=untouched_required_ids
                ).values_list("property_id", flat=True)
            )
            if not untouched_required_ids <= covered_ids:
                raise PropertyValueRejected("A required property cannot be cleared.")

        planned = []
        member_ids = set()
        member_plans = []
        for raw_id, raw_values in payload.items():
            prop = properties[_parse_uuid(raw_id, "Invalid property id.")]
            values = _require_list(raw_values)
            if prop.is_required and len(values) == 0:
                raise PropertyValueRejected("A required property cannot be cleared.")
            if not prop.is_multi and len(values) > 1:
                raise PropertyValueRejected("This property accepts a single value.")

            if prop.property_type in IssueProperty.OPTION_TYPES:
                options = _option_ids(prop, values)
                planned.extend(
                    IssuePropertyValue(property=prop, issue=issue, value_option=option, created_by=created_by)
                    for option in options
                )
            elif prop.property_type == IssueProperty.PropertyType.MEMBER:
                chosen = []
                seen = set()
                for raw in values:
                    member_id = _parse_uuid(raw, "Invalid member id.")
                    if member_id in seen:
                        raise PropertyValueRejected("This property contains duplicate values.")
                    seen.add(member_id)
                    chosen.append(member_id)
                member_ids.update(chosen)
                member_plans.append((prop, chosen))
            elif values:
                planned.append(_scalar_row(prop, issue, values[0], created_by))

        if member_ids:
            active = _active_member_ids(slug, project_id, member_ids)
            if active != member_ids:
                raise PropertyValueRejected("Member is not an active member of the project.")
            for prop, chosen in member_plans:
                planned.extend(
                    IssuePropertyValue(property=prop, issue=issue, value_member_id=member_id, created_by=created_by)
                    for member_id in chosen
                )

        IssuePropertyValue.objects.filter(issue=issue, property_id__in=property_ids).delete()
        IssuePropertyValue.objects.bulk_create(planned)
        return read_issue_property_values(slug, project_id, issue)
