/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
import { observer } from "mobx-react";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { ChevronDownOutline, PagesOutline } from "@makeplane/propel/icons";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TPage } from "@plane/types";
import { cn, getPageName } from "@plane/utils";
// components
import { ListItem } from "@/components/core/list";
import { BlockItemAction } from "@/components/pages/list/block-item-action";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";
// plane web hooks
import type { EPageStoreType } from "@/hooks/store";
import { usePage } from "@/hooks/store";
import { PageDndHOC } from "./page-drag-n-drop-HOC";

type TPageListBlock = {
  pageId: string;
  storeType: EPageStoreType;
  pageChildren?: TPage[];
  isGroup?: boolean;
  isChild?: boolean;
  isLastChild?: boolean;
  isParentDragging?: boolean;
  onDrop?: (
    draggingPageId: string,
    droppedParentId: string | null,
    droppedPageId: string | undefined,
    dropAtEndOfList: boolean
  ) => void;
};

export const PageListBlock = observer(function PageListBlock(props: TPageListBlock) {
  const {
    pageId,
    storeType,
    pageChildren = [],
    isGroup = false,
    isChild = false,
    isLastChild = false,
    isParentDragging = false,
    onDrop = () => {},
  } = props;
  // refs
  const parentRef = useRef(null);
  const [isOpen, setIsOpen] = useState(true);
  // hooks
  const page = usePage({
    pageId,
    storeType,
  });
  const { isMobile } = usePlatformOS();
  const { t } = useTranslation();
  // handle page check
  if (!page) return null;
  // derived values
  const { name, logo_props, getRedirectionLink } = page;

  return (
    <PageDndHOC page={page} isGroup={isGroup} isChild={isChild} isLastChild={isLastChild} onDrop={onDrop}>
      {(isDragging, isDroppingInPage) => (
        <div className={cn("relative", isDroppingInPage && "rounded-md ring-1 ring-accent-strong")}>
          <ListItem
            className={cn(isChild && "pl-4", (isDragging || isParentDragging) && "bg-layer-1")}
            prependTitleElement={
              <div className="flex items-center gap-1">
                {isGroup && (
                  <IconButton
                    variant="ghost"
                    size="sm"
                    aria-label={t(isOpen ? "wiki.collapse_page" : "wiki.expand_page")}
                    aria-expanded={isOpen}
                    onClick={(event) => {
                      event.preventDefault();
                      event.stopPropagation();
                      setIsOpen((previous) => !previous);
                    }}
                    icon={
                      <Icon
                        icon={
                          <ChevronDownOutline
                            className={cn("size-4 text-placeholder transition-transform", !isOpen && "-rotate-90")}
                          />
                        }
                      />
                    }
                  />
                )}
                <span className="grid size-6 shrink-0 place-items-center">
                  {logo_props?.in_use ? (
                    <Logo logo={logo_props} size={16} type="lucide" />
                  ) : (
                    <PagesOutline className="size-4 text-tertiary" />
                  )}
                </span>
              </div>
            }
            title={getPageName(name)}
            leftElementClassName="gap-2"
            itemLink={getRedirectionLink()}
            actionableItems={<BlockItemAction page={page} parentRef={parentRef} storeType={storeType} />}
            isMobile={isMobile}
            parentRef={parentRef}
          />
          {isGroup && isOpen && (
            <div className="ml-8 border-l border-subtle pl-2">
              {pageChildren.map((child, index) =>
                child.id ? (
                  <PageListBlock
                    key={child.id}
                    pageId={child.id}
                    storeType={storeType}
                    isChild
                    isLastChild={index === pageChildren.length - 1}
                    isParentDragging={isDragging}
                    onDrop={onDrop}
                  />
                ) : null
              )}
            </div>
          )}
        </div>
      )}
    </PageDndHOC>
  );
});
