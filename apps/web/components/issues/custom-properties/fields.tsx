/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { format, parseISO } from "date-fns";
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { Input } from "@makeplane/propel/components/input";
import { Button } from "@makeplane/propel/components/button";
import { DateSelect } from "@plane/blocks/property-select";
import { Select } from "@plane/blocks/select";
import { setToast } from "@plane/blocks/toast";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { useUserPermissions } from "@/hooks/store/user";
import { propertyService } from "@/services/issue/issue-property.service";
import type { IssueProperty, PropertyOption, PropertyValues } from "@/services/issue/issue-property.service";
import { propertyChanges, missingRequired } from "./values";

type Scope = { slug: string; project: string; type?: string | null; issue?: string };
export function usePropertyFields({ slug, project, type, issue }: Scope) {
  const { allowPermissions } = useUserPermissions();
  const { t } = useTranslation();
  const writable = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    slug,
    project
  );
  const url = slug && project && type ? propertyService.propertiesUrl(slug, project, type) : null;
  const key = url && issue ? propertyService.valuesUrl(slug, project, issue) : null;
  const definitions = useSWR(url, (path) => propertyService.list(path));
  const values = useSWR(key ? ([key, writable] as const) : null, ([path]) => propertyService.readValues(path), {
    shouldRetryOnError: false,
  });
  const scope = JSON.stringify([url, key]);
  const [draft, setDraft] = useState<{ scope: string; edits: PropertyValues }>({ scope, edits: {} });
  const edits = scope === draft.scope ? draft.edits : {};
  const properties = definitions.data ?? [];
  const saved = values.data ?? {};
  const changes = propertyChanges(properties, saved, edits);
  const hidden =
    (!writable && !!issue && !values.data && !values.error) ||
    values.error?.response?.status === 403 ||
    definitions.error?.response?.status === 404;
  const failed = !hidden && (definitions.error || values.error);
  const loading = definitions.isLoading || values.isLoading;
  const missing = missingRequired(properties, saved, changes);
  const valid = () => {
    if (!url || !writable || hidden) return true;
    const title = failed
      ? t("custom_fields.failed")
      : loading
        ? t("custom_fields.loading")
        : missing
          ? `${missing.name} — ${t("custom_fields.required")}`
          : undefined;
    if (title) setToast({ type: "error", title });
    return !title;
  };
  async function save(id: string) {
    if (!writable || !url || hidden || !Object.keys(changes).length) return true;
    try {
      const result = await propertyService.replaceValues(propertyService.valuesUrl(slug, project, id), changes);
      if (key) await values.mutate(result, false);
      setDraft({ scope, edits: {} });
      return true;
    } catch {
      if (!issue) setDraft({ scope, edits: {} });
      setToast({ type: "error", title: t(issue ? "custom_fields.error" : "custom_fields.save_failed") });
      return false;
    }
  }
  return {
    project,
    properties,
    values: { ...saved, ...edits },
    writable,
    hidden,
    failed,
    loading,
    valid,
    save,
    dirty: Object.keys(changes).length > 0,
    change: (id: string, value: PropertyValues[string]) => setDraft({ scope, edits: { ...edits, [id]: value } }),
  };
}

type Fields = ReturnType<typeof usePropertyFields>;
function Field({ property, fields, disabled }: { property: IssueProperty; fields: Fields; disabled: boolean }) {
  const { t } = useTranslation();
  const { id, property_type: kind, options, name } = property;
  const values = fields.values[id] ?? [];
  const first = values[0];
  const change = (value: PropertyValues[string]) => fields.change(id, value);
  const placeholder = t("custom_fields.empty");
  const ids = values.map(String);
  const getValues = () => options;
  switch (kind) {
    case "member":
      return (
        <MemberSelect
          multiple
          projectId={fields.project}
          variant="pill-sm"
          disabled={disabled}
          value={ids}
          onChange={change}
          placeholder={placeholder}
          multipleLabel={(count) => String(count)}
        />
      );
    case "date":
      return (
        <DateSelect
          variant="pill-sm"
          disabled={disabled}
          placeholder={placeholder}
          clearable={!property.is_required}
          value={first ? parseISO(String(first)) : null}
          onChange={(day) => change(day ? [format(day, "yyyy-MM-dd")] : [])}
        />
      );
    case "boolean":
      return (
        <label className="flex items-center gap-2">
          <Checkbox
            disabled={disabled}
            aria-label={name}
            indeterminate={first === undefined}
            checked={first === true}
            onCheckedChange={(checked) => change([checked === true])}
          />
          {first === undefined ? placeholder : t(first ? "custom_fields.yes" : "custom_fields.no")}
        </label>
      );
    case "multi_select":
    case "select": {
      const selection =
        kind === "multi_select"
          ? { multiple: true as const, valueIds: ids, onChange: change }
          : { value: options.find((o) => o.id === first) ?? null, onChange: (option: string) => change([option]) };
      return (
        <Select<PropertyOption>
          {...selection}
          disabled={disabled}
          getValues={getValues}
          getOptionValue={(o) => o.id}
          getOptionLabel={(o) => o.name}
          placeholder={placeholder}
        >
          <Select.Trigger<PropertyOption> variant="pill-sm" disabled={disabled}>
            {(items) => <span className="truncate">{items.map((o) => o.name).join(", ") || placeholder}</span>}
          </Select.Trigger>
        </Select>
      );
    }
    default:
      return (
        <Input
          size="md"
          aria-label={name}
          disabled={disabled}
          type={kind}
          step={kind === "number" ? "any" : undefined}
          value={String(first ?? "")}
          onChange={(event) => change(event.target.value === "" ? [] : [event.target.value])}
        />
      );
  }
}

export function PropertyFields({ fields, disabled = false }: { fields: Fields; disabled?: boolean }) {
  const { t } = useTranslation();
  if (fields.hidden) return null;
  if (fields.failed || fields.loading)
    return <p role="status">{t(fields.failed ? "custom_fields.failed" : "custom_fields.loading")}</p>;
  if (!fields.properties.length) return null;
  const readOnly = disabled || !fields.writable;
  return (
    <div className="flex flex-col gap-3 py-3 text-13">
      {fields.properties.map((property) => (
        <div key={property.id} className="flex flex-wrap items-center gap-2">
          <span className="w-28 break-words text-secondary">
            {property.name}
            {property.is_required ? " *" : ""}
          </span>
          <div className="min-w-0 flex-1">
            <Field property={property} fields={fields} disabled={readOnly} />
          </div>
          {!readOnly && !property.is_required && !!fields.values[property.id]?.length && (
            <button type="button" className="text-tertiary" onClick={() => fields.change(property.id, [])}>
              {t("custom_fields.clear")}
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export const DetailProperties = observer(function DetailProperties(
  props: Scope & { issue: string; disabled: boolean }
) {
  const fields = usePropertyFields(props);
  const { t } = useTranslation();
  const [saving, setSaving] = useState(false);
  return (
    <>
      <PropertyFields fields={fields} disabled={props.disabled || saving} />
      {fields.dirty && fields.writable && !props.disabled && !fields.hidden && (
        <Button
          size="md"
          stretch="auto"
          variant="primary"
          type="button"
          loading={saving}
          onClick={async () => {
            if (!fields.valid()) return;
            setSaving(true);
            await fields.save(props.issue);
            setSaving(false);
          }}
          label={t("save")}
        />
      )}
    </>
  );
});
