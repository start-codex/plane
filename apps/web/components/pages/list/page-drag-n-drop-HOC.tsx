/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import { draggable, dropTargetForElements } from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import { pointerOutsideOfPreview } from "@atlaskit/pragmatic-drag-and-drop/element/pointer-outside-of-preview";
import { setCustomNativeDragPreview } from "@atlaskit/pragmatic-drag-and-drop/element/set-custom-native-drag-preview";
import { attachInstruction } from "@atlaskit/pragmatic-drag-and-drop-hitbox/tree-item";
import { createRoot } from "react-dom/client";
import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import type { TPage, InstructionType } from "@plane/types";
import { DropIndicator } from "@plane/blocks/common";
import { getPageName } from "@plane/utils";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import type { TargetData } from "./page-utils";
import { getCanDrop, getInstructionFromPayload } from "./page-utils";

type Props = {
  page: TPage;
  isGroup: boolean;
  isChild: boolean;
  isLastChild: boolean;
  children: (isDragging: boolean, isDroppingInPage: boolean) => React.ReactNode;
  onDrop: (
    draggingPageId: string,
    droppedParentId: string | null,
    droppedPageId: string | undefined,
    dropAtEndOfList: boolean
  ) => void;
};

export const PageDndHOC = observer(function PageDndHOC(props: Props) {
  const { page, isGroup, isChild, isLastChild, children, onDrop } = props;
  const [isDragging, setIsDragging] = useState(false);
  const [instruction, setInstruction] = useState<InstructionType | undefined>(undefined);
  const pageRef = useRef<HTMLDivElement | null>(null);
  const { allowPermissions } = useUserPermissions();
  const { data: currentUser } = useUser();
  const isProjectAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT);
  const canReparent = isProjectAdmin || page.owned_by === currentUser?.id;

  useEffect(() => {
    const element = pageRef.current;
    if (!element || !page.id) return;

    return combine(
      draggable({
        element,
        getInitialData: () => ({
          id: page.id,
          parentId: page.parent,
          isGroup,
          isChild,
          canReparent,
        }),
        onDragStart: () => setIsDragging(true),
        onDrop: () => setIsDragging(false),
        onGenerateDragPreview: ({ nativeSetDragImage }) => {
          setCustomNativeDragPreview({
            getOffset: pointerOutsideOfPreview({ x: "0px", y: "0px" }),
            render: ({ container }) => {
              const root = createRoot(container);
              root.render(
                <div className="border-[1px] border-subtle bg-surface-1 px-3 py-2">{getPageName(page.name)}</div>
              );
              return () => root.unmount();
            },
            nativeSetDragImage,
          });
        },
      }),
      dropTargetForElements({
        element,
        canDrop: ({ source }) => getCanDrop(source, page, isChild),
        getData: ({ input, element: targetElement }) => {
          const data = {
            id: page.id,
            parentId: page.parent,
            isGroup,
            isChild,
            canReparent,
          };
          const blockedStates: InstructionType[] = [];
          if (isChild) blockedStates.push("make-child");
          if (!isLastChild) blockedStates.push("reorder-below");

          return attachInstruction(data, {
            input,
            element: targetElement,
            currentLevel: isChild ? 1 : 0,
            indentPerLevel: 0,
            mode: isLastChild ? "last-in-group" : "standard",
            block: blockedStates,
          });
        },
        onDrag: ({ self, source, location }) => setInstruction(getInstructionFromPayload(self, source, location)),
        onDragLeave: () => setInstruction(undefined),
        onDrop: ({ source, location }) => {
          setInstruction(undefined);
          const dropTargets = location?.current?.dropTargets ?? [];
          if (!dropTargets.length) return;

          const dropTarget =
            dropTargets.length > 1 ? dropTargets.find((target) => target?.data?.isChild) : dropTargets[0];
          const dropTargetData = dropTarget?.data as TargetData;
          if (!dropTarget || !dropTargetData) return;

          const dropInstruction = getInstructionFromPayload(dropTarget, source, location);
          if (!dropInstruction) return;

          const parentId = dropInstruction === "make-child" ? dropTargetData.id : dropTargetData.parentId;
          const droppedPageId = dropInstruction === "make-child" ? undefined : dropTargetData.id;
          const dropAtEndOfList = dropInstruction === "reorder-below";
          const sourceData = source.data as TargetData;
          if (!sourceData.canReparent && parentId !== sourceData.parentId) return;
          if (sourceData.id) onDrop(sourceData.id, parentId, droppedPageId, dropAtEndOfList);
        },
      })
    );
  }, [canReparent, isChild, isGroup, isLastChild, onDrop, page]);

  return (
    <div ref={pageRef} className="relative">
      <DropIndicator classNames="absolute inset-x-0 -top-1.5" isVisible={instruction === "reorder-above"} />
      {children(isDragging, instruction === "make-child")}
      {isLastChild && (
        <DropIndicator classNames="absolute inset-x-0 -bottom-1.5" isVisible={instruction === "reorder-below"} />
      )}
    </div>
  );
});
