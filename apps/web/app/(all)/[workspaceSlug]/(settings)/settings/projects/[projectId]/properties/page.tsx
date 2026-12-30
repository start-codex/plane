/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { Input } from "@makeplane/propel/components/input";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { IssueTypeSelect } from "@plane/blocks/property-select";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsPageHeader } from "@/components/settings/page-header";
import { useUserPermissions } from "@/hooks/store/user";
import { invalidateProjectIssueTypes, issueTypeService, useProjectIssueTypes } from "@/hooks/use-project-issue-types";
import { propertyService, propertyTypes } from "@/services/issue/issue-property.service";
import type { IssueProperty, PropertyInput, PropertyType } from "@/services/issue/issue-property.service";

function PropertyList({ url, admin }: { url: string; admin: boolean }) {
  const { t } = useTranslation();
  const { data, error, mutate } = useSWR(url, (path) => propertyService.list(path));
  const [editing, setEditing] = useState<IssueProperty | null | undefined>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setFailure("");
    try {
      await action();
      setEditing(undefined);
      await mutate();
    } catch (err) {
      const details = (err as { response?: { data?: Record<string, unknown> } }).response?.data;
      const message = details?.name ?? details?.options ?? details?.property_type ?? details?.error;
      setFailure(typeof message === "string" ? message : t("custom_fields.error"));
    } finally {
      setBusy(false);
    }
  }
  if (error || !data) return <p>{t(error ? "custom_fields.failed" : "custom_fields.loading")}</p>;
  return (
    <div className="flex flex-col gap-4">
      {data.length === 0 && <p>{t("custom_fields.none")}</p>}
      {data.map((item) => (
        <div key={item.id} className="flex items-center gap-3 border-b border-subtle py-3">
          <div className="grow">
            <div className="font-medium">{item.name}</div>
            <p className="text-secondary">
              {t(`custom_fields.${item.property_type}`)}
              {item.is_required ? " · " + t("custom_fields.required") : ""}
            </p>
            <p className="text-tertiary">{item.options.map((o) => o.name).join(", ")}</p>
          </div>
          {admin && editing === undefined && (
            <>
              <Button
                size="md"
                stretch="auto"
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  setFailure("");
                  setEditing(item);
                }}
                label={t("edit")}
              />
              <Button
                size="md"
                stretch="auto"
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(t("custom_fields.confirm"))) void run(() => propertyService.remove(url, item.id));
                }}
                label={t("delete")}
              />
            </>
          )}
        </div>
      ))}
      {admin &&
        (editing === undefined ? (
          <div>
            <Button
              size="md"
              stretch="auto"
              variant="secondary"
              disabled={busy}
              onClick={() => {
                setFailure("");
                setEditing(null);
              }}
              label={t("custom_fields.add")}
            />
          </div>
        ) : (
          <PropertyEditor
            initial={editing}
            busy={busy}
            cancel={() => {
              setEditing(undefined);
              setFailure("");
            }}
            save={(input) =>
              run(() => {
                const { property_type, ...patch } = input;
                return editing
                  ? propertyService.update(url, editing.id, patch)
                  : propertyService.create(url, { ...patch, property_type });
              })
            }
          />
        ))}
      {failure && <p role="alert">{failure}</p>}
    </div>
  );
}

function PropertyEditor({
  initial,
  busy,
  cancel,
  save,
}: {
  initial: IssueProperty | null;
  busy: boolean;
  cancel: () => void;
  save: (input: PropertyInput) => Promise<void>;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState(initial?.name ?? "");
  const [kind, setKind] = useState<PropertyType>(initial?.property_type ?? "text");
  const [required, setRequired] = useState(initial?.is_required ?? false);
  const [options, setOptions] = useState(
    () => initial?.options.map(({ id, name: optionName }) => ({ id, name: optionName, key: id })) ?? []
  );
  const choice = kind === "select" || kind === "multi_select";
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void save({
          name: name.trim(),
          property_type: kind,
          is_required: required,
          ...(choice
            ? {
                options: options.map((option, index) => ({
                  ...(option.id ? { id: option.id } : {}),
                  name: option.name.trim(),
                  sort_order: index,
                })),
              }
            : {}),
        });
      }}
    >
      <fieldset disabled={busy} className="flex flex-col items-start gap-4 rounded-lg border border-subtle p-4">
        <label>
          {t("custom_fields.name")}
          <Input size="md" required value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <label>
          {t("custom_fields.type")}
          <select
            className="ml-3 rounded border border-subtle bg-surface-1 p-2"
            disabled={!!initial}
            value={kind}
            onChange={(event) => setKind(event.target.value as PropertyType)}
          >
            {propertyTypes.map((type) => (
              <option key={type} value={type}>
                {t(`custom_fields.${type}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex gap-2">
          <Checkbox checked={required} onCheckedChange={(value) => setRequired(value === true)} />
          {t("custom_fields.required")}
        </label>
        {choice && (
          <>
            {options.map((option, index) => (
              <div className="flex gap-2" key={option.key}>
                <Input
                  size="md"
                  required
                  placeholder={t("custom_fields.option")}
                  value={option.name}
                  onChange={(event) =>
                    setOptions(
                      options.map((entry, i) => (i === index ? { ...entry, name: event.target.value } : entry))
                    )
                  }
                />
                <Button
                  size="md"
                  stretch="auto"
                  variant="secondary"
                  type="button"
                  onClick={() => setOptions(options.filter((_, i) => i !== index))}
                  label={t("custom_fields.remove")}
                />
              </div>
            ))}
            <Button
              size="md"
              stretch="auto"
              variant="secondary"
              type="button"
              onClick={() => setOptions([...options, { id: "", name: "", key: crypto.randomUUID() }])}
              label={t("custom_fields.add_option")}
            />
          </>
        )}
        <div className="flex gap-2">
          <Button
            size="md"
            stretch="auto"
            variant="secondary"
            type="submit"
            loading={busy}
            disabled={!name.trim() || (choice && (!options.length || options.some((o) => !o.name.trim())))}
            label={t("save")}
          />
          <Button size="md" stretch="auto" variant="secondary" type="button" onClick={cancel} label={t("cancel")} />
        </div>
      </fieldset>
    </form>
  );
}

export default observer(function PropertiesPage() {
  const { t } = useTranslation();
  const params = useParams();
  const slug = String(params.workspaceSlug);
  const project = String(params.projectId);
  const { allowPermissions } = useUserPermissions();
  const admin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, slug, project);
  const types = useProjectIssueTypes(slug, project)?.filter((item) => !item.is_epic);
  const [selected, setSelected] = useState<string>();
  const type = types?.find((item) => item.id === selected) ?? types?.find((item) => item.is_default) ?? types?.[0];
  const [settingDefault, setSettingDefault] = useState(false);
  const [defaultError, setDefaultError] = useState("");
  async function handleSetDefault(issueTypeId: string) {
    setSettingDefault(true);
    setDefaultError("");
    try {
      await issueTypeService.setDefaultIssueType(slug, project, issueTypeId);
      invalidateProjectIssueTypes(slug, project);
    } catch {
      setDefaultError(t("custom_fields.set_default_type_failed"));
    } finally {
      setSettingDefault(false);
    }
  }
  return (
    <SettingsContentWrapper header={<SettingsPageHeader leftItem={<h1>{t("custom_fields.title")}</h1>} />}>
      <div className="mx-auto flex max-w-3xl flex-col gap-6 p-6 text-13">
        {type ? (
          <>
            <div className="flex items-center gap-3">
              <IssueTypeSelect getValues={() => types ?? []} value={type} variant="select-md" onChange={setSelected} />
              {type.is_default ? (
                <span className="text-secondary">{t("custom_fields.default_type")}</span>
              ) : (
                admin && (
                  <Button
                    size="md"
                    stretch="auto"
                    variant="secondary"
                    disabled={settingDefault}
                    loading={settingDefault}
                    onClick={() => void handleSetDefault(type.id)}
                    label={t("custom_fields.set_default_type")}
                  />
                )
              )}
            </div>
            {defaultError && <p role="alert">{defaultError}</p>}
            <PropertyList
              key={project + type.id}
              url={propertyService.propertiesUrl(slug, project, type.id)}
              admin={admin}
            />
          </>
        ) : (
          <p>{t(types ? "custom_fields.no_types" : "custom_fields.loading")}</p>
        )}
      </div>
    </SettingsContentWrapper>
  );
});
