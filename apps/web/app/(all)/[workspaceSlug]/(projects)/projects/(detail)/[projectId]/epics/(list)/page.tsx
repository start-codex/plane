/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import { EUserPermissionsLevel } from "@plane/constants";
import { EUserProjectRoles } from "@plane/types";
import { DetailedEmptyState } from "@/components/empty-state/detailed-empty-state-root";
import { PageHead } from "@/components/core/page-title";
import { EpicLayoutRoot } from "@/components/issues/issue-layouts/roots/epic-layout-root";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import type { Route } from "./+types/page";

function ProjectEpicsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { t } = useTranslation();
  const { getProjectById, currentProjectDetails } = useProject();
  const { allowPermissions } = useUserPermissions();
  const router = useAppRouter();
  const project = getProjectById(projectId);
  const canManage = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT);

  if (currentProjectDetails?.epic_view === false)
    return (
      <DetailedEmptyState
        title={t("disabled_project.empty_state.epic.title")}
        description={t("disabled_project.empty_state.epic.description")}
        primaryButton={{
          text: t("disabled_project.empty_state.epic.primary_button.text"),
          onClick: () => router.push(`/${workspaceSlug}/settings/projects/${projectId}/features/epics`),
          disabled: !canManage,
        }}
      />
    );

  return (
    <>
      <PageHead title={project?.name ? `${project.name} - ${t("epic.label", { count: 2 })}` : undefined} />
      <div className="h-full w-full">
        <EpicLayoutRoot />
      </div>
    </>
  );
}

export default observer(ProjectEpicsPage);
