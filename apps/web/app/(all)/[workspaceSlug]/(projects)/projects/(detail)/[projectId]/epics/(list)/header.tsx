/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { useTranslation } from "@plane/i18n";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EIssuesStoreType } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import { EpicOutline } from "@makeplane/propel/icons";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { CountChip } from "@/components/common/count-chip";
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { useProjectCrumbProps } from "@/components/breadcrumbs/use-project-crumb-props";
import { HeaderFilters } from "@/components/issues/filters";
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";

export const EpicsListHeader = observer(function EpicsListHeader() {
  const { workspaceSlug, projectId } = useParams();
  const { t } = useTranslation();
  const projectCrumb = useProjectCrumbProps(workspaceSlug?.toString(), projectId?.toString());
  const { currentProjectDetails, loader } = useProject();
  const { issues } = useIssues(EIssuesStoreType.EPIC);
  const { toggleCreateIssueModal } = useCommandPalette();
  const { allowPermissions } = useUserPermissions();
  const count = issues.getGroupIssueCount(undefined, undefined, false);
  const canCreate = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.PROJECT);

  if (!workspaceSlug || !projectId) return null;

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs
            workspaceSlug={workspaceSlug.toString()}
            projectId={projectId.toString()}
            {...projectCrumb}
          />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label={t("epic.label", { count: 2 })}
                href={`/${workspaceSlug}/projects/${projectId}/epics/`}
                icon={<EpicOutline className="size-4 text-tertiary" />}
                isLast
              />
            }
            isLast
          />
          {count && count > 0 ? <CountChip count={count} /> : null}
        </Breadcrumbs>
      </Header.LeftItem>
      <Header.RightItem>
        <div className="hidden gap-2 md:flex">
          <HeaderFilters
            projectId={projectId.toString()}
            currentProjectDetails={currentProjectDetails}
            workspaceSlug={workspaceSlug.toString()}
            canUserCreateIssue={canCreate}
            storeType={EIssuesStoreType.EPIC}
          />
        </div>
        {canCreate && (
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            type="button"
            onClick={() => toggleCreateIssueModal(true, EIssuesStoreType.EPIC)}
            label={t("epic.add.label")}
          />
        )}
      </Header.RightItem>
    </Header>
  );
});
