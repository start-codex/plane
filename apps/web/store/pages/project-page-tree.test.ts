/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import assert from "node:assert/strict";
import test from "node:test";
import type { TPage } from "@plane/types";
// @ts-expect-error The native Node test runner loads this TypeScript module directly.
import { buildProjectPageTree, getPagePositionSortOrder } from "./project-page-tree.ts";

const page = (id: string, sort_order: number, parent: string | null = null) =>
  ({ id, sort_order, parent }) as unknown as TPage;

test("builds one level of roots and children ordered by sort_order", () => {
  const tree = buildProjectPageTree([page("child-2", 30, "root"), page("root", 20), page("child-1", 10, "root")]);

  assert.deepEqual(
    tree.map((item) => item.id),
    ["root"]
  );
  assert.deepEqual(
    tree[0].children.map((item) => item.id),
    ["child-1", "child-2"]
  );
});

test("calculates the same fractional positions as the label store", () => {
  const pages = [page("first", 10), page("second", 30), page("last", 50)];

  assert.equal(getPagePositionSortOrder(pages, 1), 20);
  assert.equal(getPagePositionSortOrder(pages, 0), 5);
  assert.equal(getPagePositionSortOrder(pages, pages.length), 10050);
  assert.equal(getPagePositionSortOrder([], 0), 65535);
});

test("treats a sort_order of 0 as a real boundary, not a missing one", () => {
  const pages = [page("first", 0), page("second", 10)];

  assert.equal(getPagePositionSortOrder(pages, 1), 5);
  assert.equal(getPagePositionSortOrder(pages, 0), 0);
  assert.equal(getPagePositionSortOrder([page("only", 0)], 1), 10000);
});
