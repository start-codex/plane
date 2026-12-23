/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import type { IInitiative, TInitiativePayload } from "@plane/types";
import { Button } from "@makeplane/propel/components/button";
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
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { useInitiative } from "@/hooks/store/use-initiative";

type Props = {
  isOpen: boolean;
  workspaceSlug: string;
  initiative?: IInitiative;
  onClose: () => void;
  onSaved?: (initiative: IInitiative) => void;
};

const EMPTY_FORM: TInitiativePayload = {
  name: "",
  description: "",
  lead: null,
  start_date: null,
  end_date: null,
  status: "planned",
};

export const InitiativeFormModal = observer(function InitiativeFormModal({
  isOpen,
  workspaceSlug,
  initiative,
  onClose,
  onSaved,
}: Props) {
  const { t } = useTranslation();
  const { createInitiative, updateInitiative } = useInitiative();
  const [form, setForm] = useState<TInitiativePayload>(EMPTY_FORM);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setForm(
      initiative
        ? {
            name: initiative.name,
            description: initiative.description,
            lead: initiative.lead,
            start_date: initiative.start_date,
            end_date: initiative.end_date,
            status: initiative.status,
          }
        : EMPTY_FORM
    );
  }, [initiative, isOpen]);

  const updateField = <K extends keyof TInitiativePayload>(field: K, value: TInitiativePayload[K]) =>
    setForm((current) => ({ ...current, [field]: value }));

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!form.name.trim()) return;
    setIsSubmitting(true);
    try {
      const saved = initiative
        ? await updateInitiative(workspaceSlug, initiative.id, form)
        : await createInitiative(workspaceSlug, { ...form, name: form.name.trim() });
      onSaved?.(saved);
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent size="sm">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t(initiative ? "workspace.initiatives.edit" : "workspace.initiatives.create")}</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <form onSubmit={handleSubmit}>
            <DialogBody>
              <div className="flex flex-col gap-4">
                <InputGroup size="md">
                  <Input
                    size="md"
                    value={form.name}
                    onChange={(event) => updateField("name", event.target.value)}
                    placeholder={t("workspace.initiatives.name_placeholder")}
                    aria-label={t("workspace.initiatives.name_placeholder")}
                    required
                  />
                </InputGroup>
                <textarea
                  className="text-sm min-h-24 rounded-md border border-subtle bg-layer-1 px-3 py-2 text-primary outline-none"
                  value={form.description}
                  onChange={(event) => updateField("description", event.target.value)}
                  placeholder={t("workspace.initiatives.description_placeholder")}
                  aria-label={t("workspace.initiatives.description_placeholder")}
                />
                <label className="text-xs flex flex-col gap-1 text-secondary">
                  {t("workspace.initiatives.status")}
                  <select
                    className="text-sm rounded-md border border-subtle bg-layer-1 px-3 py-2 text-primary"
                    value={form.status}
                    onChange={(event) => updateField("status", event.target.value as TInitiativePayload["status"])}
                  >
                    <option value="planned">{t("workspace.initiatives.status_planned")}</option>
                    <option value="in-progress">{t("workspace.initiatives.status_in_progress")}</option>
                    <option value="completed">{t("workspace.initiatives.status_completed")}</option>
                    <option value="cancelled">{t("workspace.initiatives.status_cancelled")}</option>
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <label className="text-xs flex flex-col gap-1 text-secondary">
                    {t("workspace.initiatives.start_date")}
                    <input
                      className="text-sm rounded-md border border-subtle bg-layer-1 px-3 py-2 text-primary"
                      type="date"
                      value={form.start_date ?? ""}
                      onChange={(event) => updateField("start_date", event.target.value || null)}
                    />
                  </label>
                  <label className="text-xs flex flex-col gap-1 text-secondary">
                    {t("workspace.initiatives.end_date")}
                    <input
                      className="text-sm rounded-md border border-subtle bg-layer-1 px-3 py-2 text-primary"
                      type="date"
                      value={form.end_date ?? ""}
                      onChange={(event) => updateField("end_date", event.target.value || null)}
                    />
                  </label>
                </div>
              </div>
            </DialogBody>
            <DialogActions>
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                label={t("common.cancel")}
                onClick={onClose}
                type="button"
              />
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("workspace.initiatives.save")}
                type="submit"
                loading={isSubmitting}
                disabled={isSubmitting}
              />
            </DialogActions>
          </form>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
});
