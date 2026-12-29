/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { sortBy } from "lodash-es";
import type { TPage, TPageTree } from "@plane/types";

/**
 * Builds the one-level page tree used by the project pages list.
 * Pages whose parent is not part of the current list are treated as roots so
 * filtering a parent does not hide its visible children.
 */
export const buildProjectPageTree = (pages: TPage[]): TPageTree[] => {
  const sortedPages = sortBy(pages, "sort_order");
  const pageIds = new Set(sortedPages.map((page) => page.id));
  const rootPages = sortedPages.filter((page) => !page.parent || !pageIds.has(page.parent));

  return rootPages.map((page) =>
    Object.assign({}, page, {
      children: sortedPages.filter((child) => child.parent === page.id),
    })
  );
};

export const getPagePositionSortOrder = (pages: TPage[], droppedPageIndex: number): number => {
  let prevSortOrder: number | undefined;
  let nextSortOrder: number | undefined;

  if (typeof pages[droppedPageIndex - 1] !== "undefined") {
    prevSortOrder = pages[droppedPageIndex - 1].sort_order;
  }
  if (typeof pages[droppedPageIndex] !== "undefined") {
    nextSortOrder = pages[droppedPageIndex].sort_order;
  }

  if (prevSortOrder && nextSortOrder) return (prevSortOrder + nextSortOrder) / 2;
  if (nextSortOrder) return nextSortOrder / 2;
  if (prevSortOrder) return prevSortOrder + 10000;
  return 65535;
};
