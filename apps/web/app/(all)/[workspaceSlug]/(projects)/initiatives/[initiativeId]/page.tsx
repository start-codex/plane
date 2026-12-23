/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import type { IInitiative } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { PageHead } from "@/components/core/page-title";
import { InitiativeFormModal } from "@/components/initiatives/initiative-form-modal";
import { InitiativeStatusIcon } from "@/components/initiatives/initiative-status-icon";
import { useInitiative } from "@/hooks/store/use-initiative";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";

function InitiativeDetailPage() {
  const { workspaceSlug, initiativeId } = useParams();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { getInitiativeById, fetchInitiative, attachProject, detachProject, deleteInitiative } = useInitiative();
  const { fetchProjects, workspaceProjectIds, getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  const [initiative, setInitiative] = useState<IInitiative>();
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const slug = workspaceSlug ?? "";
  const id = initiativeId ?? "";
  const canEdit = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);

  useEffect(() => {
    if (!slug || !id) return;
    let cancelled = false;
    void Promise.all([fetchInitiative(slug, id), fetchProjects(slug)])
      // oxlint-disable-next-line promise/always-return
      .then(([result]) => {
        if (cancelled) return;
        setInitiative(result);
      });
    return () => {
      cancelled = true;
    };
  }, [fetchInitiative, fetchProjects, id, slug]);

  const storeInitiative = getInitiativeById(id);
  const currentInitiative = initiative ?? storeInitiative;
  const linkedProjectIds = useMemo(
    () => new Set(currentInitiative?.projects.map((project) => project.id)),
    [currentInitiative]
  );
  const availableProjectIds = (workspaceProjectIds ?? []).filter((projectId) => !linkedProjectIds.has(projectId));

  if (!currentInitiative) return null;

  const handleAttach = async () => {
    if (!selectedProjectId) return;
    const updated = await attachProject(slug, id, selectedProjectId);
    setInitiative(updated);
    setSelectedProjectId("");
  };

  const handleDetach = async (projectId: string) => {
    await detachProject(slug, id, projectId);
    const updated = await fetchInitiative(slug, id);
    setInitiative(updated);
  };

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteInitiative(slug, id);
    } finally {
      setIsDeleting(false);
    }
    navigate(`/${slug}/initiatives`);
  };

  return (
    <>
      <PageHead title={currentInitiative.name} />
      <div className="flex h-full w-full flex-col overflow-y-auto">
        <div className="flex items-start justify-between border-b border-subtle px-8 py-6">
          <div>
            <Link to={`/${slug}/initiatives`} className="text-xs text-secondary hover:text-primary">
              {t("workspace.initiatives.title")}
            </Link>
            <h1 className="text-2xl mt-2 font-semibold text-primary">{currentInitiative.name}</h1>
            <p className="text-sm mt-2 max-w-2xl text-secondary">{currentInitiative.description}</p>
          </div>
          {canEdit && (
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                label={t("workspace.initiatives.edit")}
                onClick={() => setIsEditOpen(true)}
              />
              <Button
                variant="danger"
                size="md"
                stretch="auto"
                label={t("workspace.initiatives.delete")}
                onClick={() => setIsDeleteOpen(true)}
              />
            </div>
          )}
        </div>
        <div className="grid gap-6 p-8 lg:grid-cols-[minmax(0,1fr)_320px]">
          <section className="rounded-lg border border-subtle bg-layer-1">
            <div className="flex items-center justify-between border-b border-subtle px-5 py-4">
              <h2 className="font-medium text-primary">{t("workspace.initiatives.projects")}</h2>
              <span className="text-sm text-secondary">{currentInitiative.projects.length}</span>
            </div>
            <div className="divide-y divide-subtle">
              {currentInitiative.projects.length === 0 ? (
                <p className="text-sm px-5 py-8 text-secondary">{t("workspace.initiatives.no_projects")}</p>
              ) : (
                currentInitiative.projects.map((project) => (
                  <div key={project.id} className="flex items-center justify-between gap-4 px-5 py-4">
                    <div className="min-w-0">
                      <p className="truncate font-medium text-primary">{project.name}</p>
                      <p className="text-xs mt-1 text-secondary">
                        {t("workspace.initiatives.project_summary", {
                          completed: project.completed_issues,
                          total: project.total_issues,
                        })}
                      </p>
                    </div>
                    {canEdit && (
                      <Button
                        variant="ghost"
                        size="sm"
                        stretch="auto"
                        label={t("workspace.initiatives.remove_project")}
                        onClick={() => void handleDetach(project.id)}
                      />
                    )}
                  </div>
                ))
              )}
            </div>
          </section>
          <aside className="flex flex-col gap-5 rounded-lg border border-subtle bg-layer-1 p-5">
            <div>
              <p className="text-xs text-secondary">{t("workspace.initiatives.status")}</p>
              <p className="text-sm mt-1 flex items-center gap-1.5 text-primary">
                <InitiativeStatusIcon status={currentInitiative.status} className="size-3.5" />
                {t(`workspace.initiatives.status_${currentInitiative.status.replace("-", "_")}`)}
              </p>
            </div>
            <div>
              <p className="text-xs text-secondary">{t("workspace.initiatives.start_date")}</p>
              <p className="text-sm mt-1 text-primary">{currentInitiative.start_date ?? "—"}</p>
            </div>
            <div>
              <p className="text-xs text-secondary">{t("workspace.initiatives.end_date")}</p>
              <p className="text-sm mt-1 text-primary">{currentInitiative.end_date ?? "—"}</p>
            </div>
            {canEdit && (
              <div className="border-t border-subtle pt-5">
                <label className="text-xs flex flex-col gap-2 text-secondary">
                  {t("workspace.initiatives.select_project")}
                  <select
                    className="text-sm rounded-md border border-subtle bg-layer-1 px-3 py-2 text-primary"
                    value={selectedProjectId}
                    onChange={(event) => setSelectedProjectId(event.target.value)}
                  >
                    <option value="">{t("workspace.initiatives.select_project")}</option>
                    {availableProjectIds.map((projectId) => {
                      const project = getProjectById(projectId);
                      return project ? (
                        <option key={project.id} value={project.id}>
                          {project.name}
                        </option>
                      ) : null;
                    })}
                  </select>
                </label>
                <div className="mt-3 w-full">
                  <Button
                    variant="primary"
                    size="md"
                    stretch="full"
                    label={t("workspace.initiatives.add_project")}
                    onClick={() => void handleAttach()}
                    disabled={!selectedProjectId}
                  />
                </div>
              </div>
            )}
          </aside>
        </div>
      </div>
      {canEdit && (
        <>
          <InitiativeFormModal
            isOpen={isEditOpen}
            workspaceSlug={slug}
            initiative={currentInitiative}
            onClose={() => setIsEditOpen(false)}
            onSaved={setInitiative}
          />
          <ConfirmDialog
            isOpen={isDeleteOpen}
            handleClose={() => setIsDeleteOpen(false)}
            handleSubmit={() => void handleDelete()}
            isSubmitting={isDeleting}
            title={t("workspace.initiatives.delete")}
            content={t("workspace.initiatives.delete_confirmation")}
          />
        </>
      )}
    </>
  );
}

export default observer(InitiativeDetailPage);
