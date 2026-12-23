/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useCallback, useState } from "react";
import { useParams } from "next/navigation";
import { useTranslation } from "@plane/i18n";
import { EIssueFilterType, ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import type { TSupportedFilterTypeForUpdate } from "@plane/constants";
import { ChevronDownOutline } from "@makeplane/propel/icons";
import type { TSupportedFilterForUpdate } from "@plane/types";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
import { WorkItemsModal } from "@/components/analytics/work-items/modal";
import {
  DisplayFiltersSelection,
  FiltersDropdown,
  MobileLayoutSelection,
} from "@/components/issues/issue-layouts/filters";
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";

export const EpicsListMobileHeader = observer(function EpicsListMobileHeader() {
  const { workspaceSlug, projectId } = useParams();
  const { t } = useTranslation();
  const [analyticsModal, setAnalyticsModal] = useState(false);
  const { currentProjectDetails } = useProject();
  const { issuesFilter } = useIssues(EIssuesStoreType.EPIC);
  const activeLayout = issuesFilter.issueFilters?.displayFilters?.layout;
  const update = useCallback(
    (type: TSupportedFilterTypeForUpdate, value: TSupportedFilterForUpdate) => {
      if (workspaceSlug && projectId)
        issuesFilter.updateFilters(workspaceSlug.toString(), projectId.toString(), type, value);
    },
    [issuesFilter, projectId, workspaceSlug]
  );

  return (
    <>
      <WorkItemsModal
        isOpen={analyticsModal}
        onClose={() => setAnalyticsModal(false)}
        projectDetails={currentProjectDetails}
        isEpic
      />
      <div className="z-[13] flex justify-evenly border-b border-subtle bg-surface-1 py-2 md:hidden">
        <MobileLayoutSelection
          layouts={[EIssueLayoutTypes.LIST, EIssueLayoutTypes.KANBAN, EIssueLayoutTypes.CALENDAR]}
          onChange={(layout) => update(EIssueFilterType.DISPLAY_FILTERS, { layout })}
        />
        <FiltersDropdown
          title={t("common.display")}
          placement="bottom-end"
          menuButton={
            <span className="flex items-center">
              {t("common.display")}
              <ChevronDownOutline className="ml-2 size-4" />
            </span>
          }
        >
          <DisplayFiltersSelection
            layoutDisplayFiltersOptions={
              activeLayout ? ISSUE_DISPLAY_FILTERS_BY_PAGE.issues.layoutOptions[activeLayout] : undefined
            }
            displayFilters={issuesFilter.issueFilters?.displayFilters ?? {}}
            handleDisplayFiltersUpdate={(value) => update(EIssueFilterType.DISPLAY_FILTERS, value)}
            displayProperties={issuesFilter.issueFilters?.displayProperties ?? {}}
            handleDisplayPropertiesUpdate={(value) => update(EIssueFilterType.DISPLAY_PROPERTIES, value)}
            isEpic
          />
        </FiltersDropdown>
        <button
          type="button"
          onClick={() => setAnalyticsModal(true)}
          className="border-l border-subtle px-3 text-body-xs-regular text-secondary"
        >
          {t("common.analytics")}
        </button>
      </div>
    </>
  );
});
