/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import type { IProjectAutomation, TProjectAutomationAction, TStateGroups } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Switch } from "@makeplane/propel/components/switch";
import { Select } from "@plane/blocks/select";
import { setToast } from "@plane/blocks/toast";
import { LabelSelect } from "@/components/dropdowns/label/label-select";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
import { projectAutomationService } from "@/services/project/project-automation.service";

type Props = {
  workspaceSlug: string;
  projectId: string;
  canEdit: boolean;
};

type ActionType = TProjectAutomationAction["type"];
// key is a local-only identity for React list rendering, separate from id
// (the label/member id, which starts empty and can repeat across draft
// rows): never sent in toPayload().
type DraftAction = { key: string; type: ActionType; id: string };
type Draft = { name: string; toStateGroup: TStateGroups; actions: DraftAction[] };

let draftActionKeySeq = 0;
const newDraftActionKey = () => `draft-action-${(draftActionKeySeq += 1)}`;
type Option<T extends string> = { value: T; label: string };

const STATE_GROUPS: TStateGroups[] = ["backlog", "unstarted", "started", "completed", "cancelled"];
const ACTION_TYPES: ActionType[] = ["assign_label", "assign_to"];

const emptyDraft = (): Draft => ({
  name: "",
  toStateGroup: "started",
  actions: [{ key: newDraftActionKey(), type: "assign_label", id: "" }],
});

function toDraft(automation: IProjectAutomation): Draft {
  return {
    name: automation.name,
    toStateGroup: automation.trigger_config.to_state_group,
    actions: automation.actions.map((action) => ({
      key: newDraftActionKey(),
      type: action.type,
      id: action.type === "assign_label" ? action.label_id : action.assignee_id,
    })),
  };
}

function toPayload(draft: Draft) {
  return {
    name: draft.name.trim(),
    is_active: true,
    trigger_type: "issue_state_group_changed" as const,
    trigger_config: { to_state_group: draft.toStateGroup },
    actions: draft.actions.map((action) =>
      action.type === "assign_label"
        ? { type: action.type, label_id: action.id }
        : { type: action.type, assignee_id: action.id }
    ),
  };
}

export const ProjectTriggerActions = observer(function ProjectTriggerActions({
  workspaceSlug,
  projectId,
  canEdit,
}: Props) {
  const { t } = useTranslation();
  const { fetchProjectLabels, getLabelById } = useLabel();
  const {
    getUserDetails,
    project: { getProjectMemberIds, fetchProjectMembers },
  } = useMember();
  const [automations, setAutomations] = useState<IProjectAutomation[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [editingAutomation, setEditingAutomation] = useState<IProjectAutomation | undefined>();
  const [draft, setDraft] = useState<Draft>(emptyDraft);

  const stateOptions = useMemo<Option<TStateGroups>[]>(
    () => STATE_GROUPS.map((group) => ({ value: group, label: t(`workspace.state.${group}`) })),
    [t]
  );
  const actionOptions = useMemo<Option<ActionType>[]>(
    () =>
      ACTION_TYPES.map((type) => ({
        value: type,
        label: t(`project_settings.automations.trigger_actions.${type}`),
      })),
    [t]
  );

  const loadAutomations = useCallback(async () => {
    setIsLoading(true);
    try {
      const response = await projectAutomationService.list(workspaceSlug, projectId);
      setAutomations(response);
    } catch (error) {
      console.error(error);
      setToast({ type: "error", title: t("common.error"), message: t("common.something_went_wrong_please_try_again") });
    } finally {
      setIsLoading(false);
    }
  }, [workspaceSlug, projectId, t]);

  useEffect(() => {
    void loadAutomations();
    void fetchProjectLabels(workspaceSlug, projectId);
    void fetchProjectMembers(workspaceSlug, projectId);
  }, [loadAutomations, fetchProjectLabels, fetchProjectMembers, workspaceSlug, projectId]);

  const openCreate = () => {
    setEditingAutomation(undefined);
    setDraft(emptyDraft());
    setIsOpen(true);
  };

  const openEdit = (automation: IProjectAutomation) => {
    setEditingAutomation(automation);
    setDraft(toDraft(automation));
    setIsOpen(true);
  };

  const closeModal = () => {
    if (!isSaving) setIsOpen(false);
  };

  const updateAction = (index: number, value: Partial<DraftAction>) => {
    setDraft((current) => ({
      ...current,
      actions: current.actions.map((action, actionIndex) => (actionIndex === index ? { ...action, ...value } : action)),
    }));
  };

  const handleSave = async () => {
    if (!draft.name.trim() || draft.actions.some((action) => !action.id)) return;
    setIsSaving(true);
    try {
      const payload = toPayload(draft);
      if (editingAutomation) {
        const updated = await projectAutomationService.update(workspaceSlug, projectId, editingAutomation.id, payload);
        setAutomations((current) => current.map((automation) => (automation.id === updated.id ? updated : automation)));
      } else {
        const created = await projectAutomationService.create(workspaceSlug, projectId, payload);
        setAutomations((current) => [created, ...current]);
      }
      setIsOpen(false);
    } catch (error) {
      console.error(error);
      setToast({ type: "error", title: t("common.error"), message: t("common.something_went_wrong_please_try_again") });
    } finally {
      setIsSaving(false);
    }
  };

  const toggleAutomation = async (automation: IProjectAutomation) => {
    try {
      const updated = await projectAutomationService.update(workspaceSlug, projectId, automation.id, {
        is_active: !automation.is_active,
      });
      setAutomations((current) => current.map((item) => (item.id === updated.id ? updated : item)));
    } catch (error) {
      console.error(error);
      setToast({ type: "error", title: t("common.error"), message: t("common.something_went_wrong_please_try_again") });
    }
  };

  const removeAutomation = async (automation: IProjectAutomation) => {
    if (!window.confirm(t("project_settings.automations.trigger_actions.delete_confirmation"))) return;
    try {
      await projectAutomationService.remove(workspaceSlug, projectId, automation.id);
      setAutomations((current) => current.filter((item) => item.id !== automation.id));
    } catch (error) {
      console.error(error);
      setToast({ type: "error", title: t("common.error"), message: t("common.something_went_wrong_please_try_again") });
    }
  };

  const actionSummary = (action: TProjectAutomationAction) => {
    if (action.type === "assign_label") return getLabelById(action.label_id)?.name ?? action.label_id;
    return getUserDetails(action.assignee_id)?.display_name ?? action.assignee_id;
  };

  const memberIds = getProjectMemberIds(projectId, false) ?? [];
  const selectedState = stateOptions.find((option) => option.value === draft.toStateGroup) ?? stateOptions[0];

  return (
    <section className="mt-6">
      <div className="mb-3 flex items-center justify-between gap-4">
        <div>
          <h3 className="text-body-md-medium">{t("project_settings.automations.trigger_actions.title")}</h3>
          <p className="mt-1 text-body-sm-regular text-secondary">
            {t("project_settings.automations.trigger_actions.description")}
          </p>
        </div>
        {canEdit && (
          <Button
            variant="primary"
            size="sm"
            stretch="auto"
            label={t("project_settings.automations.trigger_actions.new_rule")}
            onClick={openCreate}
          />
        )}
      </div>

      {isLoading ? (
        <div className="rounded-lg border border-subtle bg-layer-2 px-4 py-8 text-center text-body-sm-regular text-secondary">
          {t("common.loading")}
        </div>
      ) : automations.length === 0 ? (
        <div className="rounded-lg border border-subtle bg-layer-2 px-4 py-8 text-center text-body-sm-regular text-secondary">
          {t("project_settings.automations.trigger_actions.empty")}
        </div>
      ) : (
        <div className="divide-y divide-subtle overflow-hidden rounded-lg border border-subtle bg-layer-2">
          {automations.map((automation) => (
            <div key={automation.id} className="flex flex-wrap items-center gap-4 px-4 py-3">
              <div className="min-w-52 flex-1">
                <div className="text-body-sm-medium">{automation.name}</div>
                <div className="mt-1 text-body-xs-regular text-secondary">
                  {t("project_settings.automations.trigger_actions.when")}{" "}
                  {t(`workspace.state.${automation.trigger_config.to_state_group}`)} ·{" "}
                  {automation.actions.map(actionSummary).join(", ")}
                </div>
              </div>
              <Switch
                size="sm"
                checked={automation.is_active}
                disabled={!canEdit}
                onCheckedChange={() => void toggleAutomation(automation)}
                aria-label={automation.is_active ? t("common.enabled") : t("common.disabled")}
              />
              {canEdit && (
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("common.actions.edit")}
                    onClick={() => openEdit(automation)}
                  />
                  <Button
                    variant="secondary"
                    size="sm"
                    stretch="auto"
                    label={t("common.actions.delete")}
                    onClick={() => void removeAutomation(automation)}
                  />
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <Dialog open={isOpen} onOpenChange={(open) => !open && closeModal()}>
        <DialogContent size="lg">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>
                  {t(
                    editingAutomation
                      ? "project_settings.automations.trigger_actions.edit_rule"
                      : "project_settings.automations.trigger_actions.new_rule"
                  )}
                </DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-5">
                <label className="flex flex-col gap-2 text-body-sm-medium">
                  {t("common.name")}
                  <Input
                    size="lg"
                    value={draft.name}
                    placeholder={t("project_settings.automations.trigger_actions.name_placeholder")}
                    onChange={(event) => setDraft((current) => ({ ...current, name: event.target.value }))}
                  />
                </label>
                <div className="flex flex-col gap-2 text-body-sm-medium">
                  <span>{t("project_settings.automations.trigger_actions.when")}</span>
                  <Select<Option<TStateGroups>>
                    getValues={() => stateOptions}
                    value={selectedState}
                    onChange={(value) => setDraft((current) => ({ ...current, toStateGroup: value as TStateGroups }))}
                    getOptionValue={(option) => option.value}
                    getOptionLabel={(option) => option.label}
                  >
                    <Select.Trigger variant="select-md">
                      <Select.Value />
                    </Select.Trigger>
                  </Select>
                </div>
                <div className="flex flex-col gap-3">
                  <div className="flex items-center justify-between">
                    <span className="text-body-sm-medium">
                      {t("project_settings.automations.trigger_actions.actions")}
                    </span>
                    <Button
                      variant="secondary"
                      size="sm"
                      stretch="auto"
                      label={t("project_settings.automations.trigger_actions.add_action")}
                      onClick={() =>
                        setDraft((current) => ({
                          ...current,
                          actions: [...current.actions, { key: newDraftActionKey(), type: "assign_label", id: "" }],
                        }))
                      }
                    />
                  </div>
                  {draft.actions.map((action, index) => {
                    const selectedActionType =
                      actionOptions.find((option) => option.value === action.type) ?? actionOptions[0];
                    return (
                      <div
                        key={action.key}
                        className="flex flex-col gap-2 rounded-md border border-subtle p-3"
                      >
                        <div className="flex items-center gap-2">
                          <Select<Option<ActionType>>
                            getValues={() => actionOptions}
                            value={selectedActionType}
                            onChange={(value) => updateAction(index, { type: value as ActionType, id: "" })}
                            getOptionValue={(option) => option.value}
                            getOptionLabel={(option) => option.label}
                          >
                            <Select.Trigger variant="select-md">
                              <Select.Value />
                            </Select.Trigger>
                          </Select>
                          {draft.actions.length > 1 && (
                            <Button
                              variant="secondary"
                              size="sm"
                              stretch="auto"
                              label={t("project_settings.automations.trigger_actions.remove_action")}
                              onClick={() =>
                                setDraft((current) => ({
                                  ...current,
                                  actions: current.actions.filter((_, actionIndex) => actionIndex !== index),
                                }))
                              }
                            />
                          )}
                        </div>
                        {action.type === "assign_label" ? (
                          <LabelSelect
                            projectId={projectId}
                            value={action.id ? [action.id] : []}
                            onChange={(ids) => updateAction(index, { id: ids[0] ?? "" })}
                            variant="select-md"
                            placeholder={t("common.labels")}
                          />
                        ) : (
                          <MemberSelect
                            projectId={projectId}
                            memberIds={memberIds}
                            value={action.id}
                            onChange={(id) => updateAction(index, { id })}
                            variant="select-md"
                            placeholder={t("common.members")}
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              label={t("common.cancel")}
              onClick={closeModal}
              disabled={isSaving}
            />
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={isSaving ? t("common.saving") : t("project_settings.automations.trigger_actions.save")}
              onClick={() => void handleSave()}
              disabled={isSaving || !draft.name.trim() || draft.actions.some((action) => !action.id)}
            />
          </DialogActions>
        </DialogContent>
      </Dialog>
    </section>
  );
});
