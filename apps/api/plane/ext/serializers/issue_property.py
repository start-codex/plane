# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import math

from django.db import transaction
from rest_framework import serializers

from plane.ext.models import IssueProperty, IssuePropertyOption, IssuePropertyValue


class IssuePropertyOptionSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = IssuePropertyOption
        fields = ["id", "name", "sort_order"]
        extra_kwargs = {"sort_order": {"required": False}}

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Option name is required.")
        return value

    def validate_sort_order(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError("sort_order must be a finite number")
        return value


class IssuePropertySerializer(serializers.ModelSerializer):
    options = IssuePropertyOptionSerializer(many=True, required=False)

    class Meta:
        model = IssueProperty
        fields = ["id", "name", "property_type", "is_required", "sort_order", "options"]
        read_only_fields = ["id"]
        extra_kwargs = {
            "is_required": {"required": False},
            "sort_order": {"required": False},
        }
        # Uniqueness is partial (live rows only). The stock validator does not understand soft-delete.
        validators = []

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        return value

    def validate_sort_order(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError("sort_order must be a finite number")
        return value

    def validate(self, attrs):
        if self.instance is not None and "property_type" in attrs:
            if attrs["property_type"] != self.instance.property_type:
                raise serializers.ValidationError({"property_type": "property_type cannot be changed."})

        name = attrs.get("name", getattr(self.instance, "name", None))
        issue_type_id = self.context.get("issue_type_id")
        if self.instance is not None and issue_type_id is None:
            issue_type_id = self.instance.issue_type_id
        if name and issue_type_id is not None:
            conflict = IssueProperty.objects.filter(issue_type_id=issue_type_id, name=name)
            if self.instance is not None:
                conflict = conflict.exclude(pk=self.instance.pk)
            if conflict.exists():
                raise serializers.ValidationError(
                    {"name": "A property with this name already exists for this work item type."}
                )

        if "options" not in attrs:
            return attrs

        property_type = attrs.get("property_type", getattr(self.instance, "property_type", None))
        if property_type not in IssueProperty.OPTION_TYPES:
            raise serializers.ValidationError(
                {"options": "Options are only allowed on select and multi_select properties."}
            )

        options = attrs["options"]
        names = [option["name"] for option in options]
        if len(names) != len(set(names)):
            raise serializers.ValidationError({"options": "Option names must be unique."})

        if self.instance is None:
            if any(option.get("id") for option in options):
                raise serializers.ValidationError(
                    {"options": "New properties cannot reference existing options."}
                )
            return attrs

        existing_ids = set(self.instance.options.values_list("id", flat=True))
        for option in options:
            option_id = option.get("id")
            if option_id is not None and option_id not in existing_ids:
                raise serializers.ValidationError({"options": "Option does not belong to this property."})
        return attrs

    def create(self, validated_data):
        options = validated_data.pop("options", [])
        with transaction.atomic():
            prop = IssueProperty.objects.create(**validated_data)
            self._write_options(prop, options)
        return prop

    def update(self, instance, validated_data):
        options = validated_data.pop("options", None)
        with transaction.atomic():
            for field, value in validated_data.items():
                setattr(instance, field, value)
            instance.save()
            if options is not None:
                self._write_options(instance, options)
        return instance

    def _write_options(self, prop, options):
        existing = {option.id: option for option in prop.options.all()}
        kept_ids = {option["id"] for option in options if option.get("id")}
        removed_ids = [option_id for option_id in existing if option_id not in kept_ids]
        if removed_ids:
            IssuePropertyValue.objects.filter(value_option_id__in=removed_ids).delete()
            IssuePropertyOption.objects.filter(id__in=removed_ids).delete()

        # Park kept names so two options can swap names inside this transaction.
        for option in existing.values():
            if option.id in kept_ids:
                option.property = prop
                option.name = f"~{option.id.hex}"
                option.save(update_fields=["name"])

        for data in options:
            option_id = data.get("id")
            if option_id:
                option = existing[option_id]
                option.property = prop
                option.name = data["name"]
                update_fields = ["name"]
                if "sort_order" in data:
                    option.sort_order = data["sort_order"]
                    update_fields.append("sort_order")
                option.save(update_fields=update_fields)
                continue
            kwargs = {"property": prop, "name": data["name"]}
            if "sort_order" in data:
                kwargs["sort_order"] = data["sort_order"]
            IssuePropertyOption.objects.create(**kwargs)
