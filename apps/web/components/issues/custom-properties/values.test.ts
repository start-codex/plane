/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import test from "node:test";
import type { IssueProperty, PropertyType } from "@/services/issue/issue-property.service";
// @ts-expect-error The native Node test runner loads this TypeScript module directly.
import { propertyChanges, missingRequired } from "./values.ts";

function property(kind: PropertyType): IssueProperty {
  return { id: kind, name: kind, property_type: kind, is_required: true, sort_order: 0, options: [] };
}

test("only sends changed fields for the selected type, including explicit clears", () => {
  const fields = [property("text"), property("select"), property("date")];
  assert.deepEqual(
    propertyChanges(
      fields,
      { text: ["old"], select: ["x"], date: ["2026-01-01"] },
      { text: [], select: ["x"], member: ["other"] }
    ),
    { text: [] }
  );
});
test("preserves false and zero and serializes fractional input as a number", () => {
  const fields = [property("number"), property("boolean")];
  const changes = propertyChanges(fields, {}, { number: ["0"], boolean: [false] });
  assert.deepEqual(changes, { number: [0], boolean: [false] });
  assert.equal(missingRequired(fields, {}, changes), undefined);
  assert.deepEqual(propertyChanges(fields, {}, { number: ["-1.25"] }), { number: [-1.25] });
});
test("a required field can reuse saved values but cannot be cleared", () => {
  const fields = [property("member")];
  assert.equal(missingRequired(fields, { member: ["a"] }, {}), undefined);
  assert.equal(missingRequired(fields, { member: ["a"] }, { member: [] }), fields[0]);
  assert.equal(missingRequired(fields, {}, {}), fields[0]);
});
test("replaces the entire selection for both multi-valued kinds", () => {
  const edits = { member: ["a", "b"], multi_select: ["x", "y"] };
  assert.deepEqual(
    propertyChanges([property("member"), property("multi_select")], { member: ["c"], multi_select: ["z"] }, edits),
    edits
  );
});
