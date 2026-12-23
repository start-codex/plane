/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { Button } from "@makeplane/propel/components/button";
import { PageHead } from "@/components/core/page-title";
import { InitiativeFormModal } from "@/components/initiatives/initiative-form-modal";
import { InitiativeStatusIcon } from "@/components/initiatives/initiative-status-icon";
import { useInitiative } from "@/hooks/store/use-initiative";
import { useUserPermissions } from "@/hooks/store/user";

function InitiativesPage() {
  const { workspaceSlug } = useParams();
  const { t } = useTranslation();
  const { initiativeMap, workspaceInitiativeIds, fetchWorkspaceInitiatives, getInitiativeById } = useInitiative();
  const { allowPermissions } = useUserPermissions();
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<string>();
  const slug = workspaceSlug ?? "";
  const canEdit = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);

  useEffect(() => {
    if (slug) void fetchWorkspaceInitiatives(slug);
  }, [fetchWorkspaceInitiatives, slug]);

  const ids = workspaceInitiativeIds[slug] ?? [];
  return (
    <>
      <PageHead title={t("workspace.initiatives.title")} />
      <div className="flex h-full w-full flex-col overflow-y-auto">
        <div className="flex items-center justify-between border-b border-subtle px-8 py-5">
          <div>
            <h1 className="text-xl font-semibold text-primary">{t("workspace.initiatives.title")}</h1>
            <p className="text-sm mt-1 text-secondary">{t("workspace.initiatives.description")}</p>
          </div>
          {canEdit && (
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={t("workspace.initiatives.create")}
              onClick={() => {
                setEditingId(undefined);
                setIsModalOpen(true);
              }}
            />
          )}
        </div>
        <div className="grid gap-4 p-8 md:grid-cols-2 xl:grid-cols-3">
          {ids.length === 0 ? (
            <div className="col-span-full py-24">
              <EmptyStateDetailed
                assetKey="initiative"
                title={t("workspace.initiatives.empty_title")}
                description={t("workspace.initiatives.empty_description")}
                align="center"
                actions={
                  canEdit
                    ? [
                        {
                          label: t("workspace.initiatives.create"),
                          variant: "primary",
                          onClick: () => {
                            setEditingId(undefined);
                            setIsModalOpen(true);
                          },
                        },
                      ]
                    : undefined
                }
              />
            </div>
          ) : (
            ids.map((id) => {
              const initiative = getInitiativeById(id);
              if (!initiative) return null;
              return (
                <Link
                  key={initiative.id}
                  to={`/${slug}/initiatives/${initiative.id}`}
                  className="rounded-lg border border-subtle bg-layer-1 p-5 transition-colors hover:bg-layer-2"
                >
                  <div className="flex items-start justify-between gap-3">
                    <h2 className="font-medium text-primary">{initiative.name}</h2>
                    <span className="text-xs flex items-center gap-1 text-secondary">
                      <InitiativeStatusIcon status={initiative.status} className="size-3" />
                      {t(`workspace.initiatives.status_${initiative.status.replace("-", "_")}`)}
                    </span>
                  </div>
                  <p className="text-sm mt-2 line-clamp-2 min-h-10 text-secondary">{initiative.description}</p>
                  <div className="text-xs mt-4 flex items-center justify-between text-tertiary">
                    <span>{t("workspace.initiatives.projects")}</span>
                    <span>{initiative.projects.length}</span>
                  </div>
                </Link>
              );
            })
          )}
        </div>
      </div>
      {canEdit && (
        <InitiativeFormModal
          isOpen={isModalOpen}
          workspaceSlug={slug}
          initiative={editingId ? initiativeMap[editingId] : undefined}
          onClose={() => setIsModalOpen(false)}
        />
      )}
    </>
  );
}

export default observer(InitiativesPage);
