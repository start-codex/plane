/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { extractInstruction } from "@atlaskit/pragmatic-drag-and-drop-hitbox/tree-item";
import type { IPragmaticPayloadLocation, InstructionType, TDropTarget, TPage } from "@plane/types";

export type TargetData = {
  id: string;
  parentId: string | null;
  isGroup: boolean;
  isChild: boolean;
  canReparent: boolean;
};

export const getInstructionFromPayload = (
  dropTarget: TDropTarget,
  source: TDropTarget,
  location: IPragmaticPayloadLocation
): InstructionType | undefined => {
  const dropTargetData = dropTarget?.data as TargetData;
  const sourceData = source?.data as TargetData;
  const allDropTargets = location?.current?.dropTargets;

  if (allDropTargets?.length > 1 && dropTargetData?.isGroup) return "make-child";
  if (!dropTargetData || !sourceData) return undefined;

  let instruction = extractInstruction(dropTargetData)?.type;
  if (instruction === "instruction-blocked") instruction = dropTargetData.isChild ? "reorder-above" : "make-child";

  // Groups stay at the root level. A user without the required permission can
  // still reorder the page, but cannot change its parent.
  if (instruction === "make-child" && (sourceData.isGroup || !sourceData.canReparent)) instruction = "reorder-above";

  return instruction;
};

export const getCanDrop = (source: TDropTarget, page: TPage | undefined, isCurrentChild: boolean) => {
  const sourceData = source?.data as TargetData;
  if (!sourceData) return false;

  // A page cannot be dropped on itself or on its current child.
  if (sourceData.id === page?.id || sourceData.id === page?.parent) return false;
  // Reordering is allowed only within the current parent for users who cannot
  // re-parent this page.
  if (!sourceData.canReparent && sourceData.parentId !== page?.parent) return false;
  if (isCurrentChild && sourceData.isGroup) return false;

  return true;
};
