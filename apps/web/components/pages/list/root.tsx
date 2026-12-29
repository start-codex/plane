/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useCallback } from "react";
// types
import type { TPageNavigationTabs } from "@plane/types";
// components
import { ListLayout } from "@/components/core/list";
// plane web hooks
import type { EPageStoreType } from "@/hooks/store";
import { usePageStore } from "@/hooks/store";
// local imports
import { PageListBlock } from "./block";

type TPagesListRoot = {
  pageType: TPageNavigationTabs;
  storeType: EPageStoreType;
};

export const PagesListRoot = observer(function PagesListRoot(props: TPagesListRoot) {
  const { pageType, storeType } = props;
  // store hooks
  const { getCurrentProjectFilteredPageTreeByTab, updatePagePosition } = usePageStore(storeType);
  // derived values
  const pageTree = getCurrentProjectFilteredPageTreeByTab(pageType);

  const onDrop = useCallback(
    (
      draggingPageId: string,
      droppedParentId: string | null,
      droppedPageId: string | undefined,
      dropAtEndOfList: boolean
    ) => {
      void updatePagePosition(draggingPageId, droppedParentId, droppedPageId, dropAtEndOfList);
    },
    [updatePagePosition]
  );

  if (!pageTree) return <></>;
  return (
    <ListLayout>
      {pageTree.map((page, index) => (
        <PageListBlock
          key={page.id}
          pageId={page.id as string}
          storeType={storeType}
          pageChildren={page.children}
          isGroup={page.children.length > 0}
          isLastChild={index === pageTree.length - 1}
          onDrop={onDrop}
        />
      ))}
    </ListLayout>
  );
});
