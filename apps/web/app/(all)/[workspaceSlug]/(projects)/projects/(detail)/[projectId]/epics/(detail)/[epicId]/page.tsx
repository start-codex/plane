/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { redirect } from "react-router";
import { useTranslation } from "@plane/i18n";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { LogoSpinner } from "@/components/common/logo-spinner";
import { useAppRouter } from "@/hooks/use-app-router";
import { IssueService } from "@/services/issue/issue.service";
import type { Route } from "./+types/page";

const issueService = new IssueService();

export async function clientLoader({ params }: Route.ClientLoaderArgs) {
  const { workspaceSlug, projectId, epicId } = params;
  try {
    const data = await issueService.getIssueMetaFromURL(workspaceSlug, projectId, epicId);
    if (data) throw redirect(`/${workspaceSlug}/browse/${data.project_identifier}-${data.sequence_id}`);
    return { error: true, workspaceSlug };
  } catch (error) {
    if (error instanceof Response) throw error;
    return { error: true, workspaceSlug };
  }
}

export default function EpicDetailsPage({ loaderData }: Route.ComponentProps) {
  const router = useAppRouter();
  const { t } = useTranslation();
  if (loaderData.error)
    return (
      <div className="flex size-full items-center justify-center">
        <EmptyStateDetailed
          align="center"
          assetKey="work-item"
          assetClassName="size-40"
          title={t("epic.empty_state.detail.title")}
          description={t("epic.empty_state.detail.description")}
          actions={[
            {
              label: t("epic.empty_state.detail.primary_button.text"),
              variant: "primary",
              onClick: () => router.push(`/${loaderData.workspaceSlug}/projects`),
            },
          ]}
        />
      </div>
    );
  return (
    <div className="flex size-full items-center justify-center">
      <LogoSpinner />
    </div>
  );
}
