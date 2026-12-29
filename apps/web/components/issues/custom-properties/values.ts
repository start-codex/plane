/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IssueProperty, PropertyValues } from "@/services/issue/issue-property.service";

export function propertyChanges(properties: IssueProperty[], saved: PropertyValues, edits: PropertyValues) {
  const changes: PropertyValues = {};
  for (const { id, property_type } of properties) {
    const values = edits[id];
    if (!values) continue;
    const next = property_type === "number" ? values.map(Number) : values;
    const previous = saved[id] ?? [];
    if (previous.length !== next.length || next.some((value, index) => value !== previous[index])) changes[id] = next;
  }
  return changes;
}

export function missingRequired(properties: IssueProperty[], saved: PropertyValues, changes: PropertyValues) {
  return properties.find(({ id, is_required }) => is_required && !(changes[id] ?? saved[id])?.length);
}
