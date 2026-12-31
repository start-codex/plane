/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { Icon } from "@makeplane/propel/components/icon";
import { InputField } from "@makeplane/propel/components/input-field";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { FieldLabel } from "@makeplane/propel/elements/field";
import { PropertiesOutline, TickOutline } from "@makeplane/propel/icons";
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
  if (error || !data)
    return <p className="px-5 py-4 text-secondary">{t(error ? "custom_fields.failed" : "custom_fields.loading")}</p>;
  const isEmpty = data.length === 0;
  return (
    <div className="flex flex-col">
      {data.map((item) => (
        <div key={item.id} className="flex items-center gap-3 border-b border-subtle px-5 py-3 last:border-b-0">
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
      {isEmpty && editing === undefined && (
        <div className="flex flex-col items-center gap-3 px-5 py-12 text-center">
          <div className="flex size-12 items-center justify-center rounded-full bg-layer-1">
            <Icon icon={PropertiesOutline} size="lg" tint="tertiary" />
          </div>
          <div className="flex flex-col gap-1">
            <p className="font-medium">{t("custom_fields.none")}</p>
            <p className="max-w-xs text-secondary">{t("custom_fields.none_description")}</p>
          </div>
          {admin && (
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
          )}
        </div>
      )}
      {editing !== undefined && (
        <div className="px-5 py-4">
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
        </div>
      )}
      {admin && !isEmpty && editing === undefined && (
        <div className="px-5 py-4">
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
      )}
      {failure && (
        <p role="alert" className="px-5 pb-4 text-danger-primary">
          {failure}
        </p>
      )}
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
      <fieldset disabled={busy} className="flex w-full flex-col items-start gap-4 rounded-lg border border-subtle p-4">
        <InputField
          size="lg"
          orientation="vertical"
          id="property-name"
          name="name"
          type="text"
          label={t("custom_fields.name")}
          required
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <div className="flex flex-col gap-1.5">
          <FieldLabel size="lg" inset={false} htmlFor="property-type">
            {t("custom_fields.type")}
          </FieldLabel>
          <Select<PropertyType>
            items={Object.fromEntries(propertyTypes.map((type) => [type, t(`custom_fields.${type}`)]))}
            value={kind}
            onValueChange={(next) => next && setKind(next)}
            disabled={!!initial}
          >
            <SelectTrigger id="property-type" size="lg" />
            <SelectContent side="bottom" align="start">
              <SelectList>
                {propertyTypes.map((type) => (
                  <SelectItem key={type} value={type} size="lg" label={t(`custom_fields.${type}`)} />
                ))}
              </SelectList>
            </SelectContent>
          </Select>
        </div>
        <CheckboxField
          size="lg"
          label={t("custom_fields.required")}
          checked={required}
          onCheckedChange={(value) => setRequired(value === true)}
        />
        {choice && (
          <>
            {options.map((option, index) => (
              <div className="flex items-end gap-2" key={option.key}>
                <InputField
                  size="lg"
                  orientation="vertical"
                  required
                  label={t("custom_fields.option")}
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
  const admin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, slug, project);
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
          <div className="rounded-lg border border-subtle bg-surface-1">
            <div className="flex flex-col gap-1.5 border-b border-subtle px-5 py-4">
              <FieldLabel size="lg" inset={false}>
                {t("custom_fields.work_item_type")}
              </FieldLabel>
              <div className="flex items-center gap-3">
                <IssueTypeSelect
                  getValues={() => types ?? []}
                  value={type}
                  variant="select-md"
                  onChange={setSelected}
                />
                {type.is_default ? (
                  <Badge
                    variant="success"
                    size="sm"
                    startIcon={<Icon icon={TickOutline} />}
                    label={t("custom_fields.default_type")}
                  />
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
            </div>
            {defaultError && (
              <p role="alert" className="px-5 pt-4 text-danger-primary">
                {defaultError}
              </p>
            )}
            <PropertyList
              key={project + type.id}
              url={propertyService.propertiesUrl(slug, project, type.id)}
              admin={admin}
            />
          </div>
        ) : (
          <p>{t(types ? "custom_fields.no_types" : "custom_fields.loading")}</p>
        )}
      </div>
    </SettingsContentWrapper>
  );
});
