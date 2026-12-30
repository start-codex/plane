/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import {
  Dialog,
  DialogContent,
  DialogActions,
  DialogBody,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { InputField } from "@makeplane/propel/components/input-field";
import { FieldLabel } from "@makeplane/propel/elements/field";
import { useTranslation } from "@plane/i18n";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsPageHeader } from "@/components/settings/page-header";
import { IntegrationService } from "@/services/integrations";
import type { AppCredentials, ApplicationInput } from "@/services/integrations";
import type { Route } from "./+types/page";

const service = new IntegrationService();
const scopes = ["read", "write", "workspaces:read", "projects:read", "projects:write", "issues:read", "issues:write"];

function ApplicationForm({
  busy,
  onCreate,
  onCancel,
}: {
  busy: boolean;
  onCreate: (input: ApplicationInput) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [input, setInput] = useState<ApplicationInput>({
    name: "",
    setup_url: "",
    redirect_uri: "",
    webhook_url: "",
    enable_app_mentions: false,
    grant_type: "client_credentials",
    scopes: [],
  });
  const fields = {
    name: t("workspace_settings.settings.applications.app_name_title"),
    setup_url: t("workspace_settings.settings.applications.setup_url.label"),
    redirect_uri: t("integrations.redirect_uri"),
    webhook_url: t("workspace_settings.settings.applications.webhook_url_title"),
  };
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void onCreate(input);
      }}
    >
      <fieldset disabled={busy} className="flex flex-col items-start gap-4 rounded-lg border border-subtle p-5">
        {(Object.keys(fields) as (keyof typeof fields)[]).map((field) => (
          <InputField
            key={field}
            size="lg"
            orientation="vertical"
            name={field}
            id={field}
            label={fields[field]}
            type={field === "name" ? "text" : "url"}
            required={field === "name" || field === "redirect_uri"}
            value={input[field]}
            onChange={(event) => setInput({ ...input, [field]: event.target.value })}
          />
        ))}
        <FieldLabel size="lg" inset={false} htmlFor="grant_type">
          {t("integrations.token_type")}
        </FieldLabel>
        <select
          id="grant_type"
          name="grant_type"
          value={input.grant_type}
          className="w-full rounded-md border border-subtle bg-surface-1 p-2 text-primary"
          onChange={(event) =>
            setInput({
              ...input,
              grant_type: event.target.value === "authorization_code" ? "authorization_code" : "client_credentials",
            })
          }
        >
          <option value="client_credentials">{t("integrations.bot_token")}</option>
          <option value="authorization_code">{t("integrations.user_token")}</option>
        </select>
        <CheckboxField
          size="lg"
          label={t("workspace_settings.settings.applications.enable_app_mentions")}
          checked={input.enable_app_mentions}
          onCheckedChange={(value) => setInput({ ...input, enable_app_mentions: value === true })}
        />
        <FieldLabel size="lg" inset={false}>
          {t("workspace_settings.settings.applications.scopes")}
        </FieldLabel>
        <div className="grid gap-3 sm:grid-cols-2">
          {scopes.map((scope) => (
            <CheckboxField
              key={scope}
              size="lg"
              label={scope}
              checked={input.scopes.includes(scope)}
              onCheckedChange={(value) =>
                setInput({
                  ...input,
                  scopes: value === true ? [...input.scopes, scope] : input.scopes.filter((item) => item !== scope),
                })
              }
            />
          ))}
        </div>
        <div className="flex gap-2">
          <Button
            size="md"
            stretch="auto"
            variant="primary"
            type="submit"
            disabled={!input.name.trim() || !input.scopes.length}
            loading={busy}
            label={t("workspace_settings.settings.applications.create_app")}
          />
          <Button size="md" stretch="auto" variant="secondary" type="button" onClick={onCancel} label={t("cancel")} />
        </div>
      </fieldset>
    </form>
  );
}

function Applications({ slug }: { slug: string }) {
  const { t } = useTranslation();
  const url = `/api/workspaces/${slug}/applications/`;
  const { data, error, mutate } = useSWR(url, (path) => service.listApplications(path));
  const [creating, setCreating] = useState(false);
  const [credentials, setCredentials] = useState<AppCredentials>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setFailed(false);
    try {
      await action();
      await mutate();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }
  if (!data)
    return (
      <p>
        {error?.response?.status === 404
          ? t("integrations.not_enabled", { name: "OAuth" })
          : error
            ? t("integrations.error_fetching_supported_integrations")
            : t("loading")}
      </p>
    );
  return (
    <>
      {credentials ? (
        <Dialog
          open
          disablePointerDismissal
          onOpenChange={(open) => {
            if (!open) setCredentials(undefined);
          }}
        >
          <DialogContent size="md">
            <DialogMain>
              <DialogHeader>
                <DialogHeading>
                  <DialogTitle>{t("workspace_settings.settings.applications.app_created.title")}</DialogTitle>
                  <DialogDescription>{t("integrations.save_credentials")}</DialogDescription>
                </DialogHeading>
              </DialogHeader>
              <DialogBody>
                <div className="flex flex-col gap-3">
                  <InputField
                    size="lg"
                    orientation="vertical"
                    readOnly
                    label={t("workspace_settings.settings.applications.client_id")}
                    value={credentials.client_id}
                  />
                  <InputField
                    size="lg"
                    orientation="vertical"
                    readOnly
                    label={t("workspace_settings.settings.applications.client_secret")}
                    value={credentials.client_secret}
                  />
                </div>
              </DialogBody>
            </DialogMain>
            <DialogActions>
              <Button
                size="md"
                stretch="auto"
                variant="primary"
                label={t("close")}
                onClick={() => setCredentials(undefined)}
              />
            </DialogActions>
          </DialogContent>
        </Dialog>
      ) : creating ? (
        <Dialog
          open
          disablePointerDismissal
          onOpenChange={(open) => {
            if (!open && !busy) {
              setCreating(false);
              setFailed(false);
            }
          }}
        >
          <DialogContent size="md">
            <DialogMain>
              <DialogHeader>
                <DialogHeading>
                  <DialogTitle>{t("workspace_settings.settings.applications.create_app")}</DialogTitle>
                </DialogHeading>
              </DialogHeader>
              <DialogBody>
                <ApplicationForm
                  busy={busy}
                  onCancel={() => {
                    setCreating(false);
                    setFailed(false);
                  }}
                  onCreate={(input) =>
                    run(async () => {
                      const { client_id, client_secret } = await service.createApplication(url, input);
                      setCreating(false);
                      setCredentials({ client_id, client_secret });
                    })
                  }
                />
                {failed && (
                  <p role="alert" className="text-danger-primary">
                    {t("something_went_wrong")}
                  </p>
                )}
              </DialogBody>
            </DialogMain>
          </DialogContent>
        </Dialog>
      ) : (
        <Button
          size="md"
          stretch="auto"
          variant="primary"
          disabled={busy}
          label={t("integrations.build_your_own")}
          onClick={() => {
            setFailed(false);
            setCreating(true);
          }}
        />
      )}
      {!creating && failed && (
        <p role="alert" className="text-danger-primary">
          {t("something_went_wrong")}
        </p>
      )}
      {data.map((app) => (
        <div key={app.id} className="flex items-center gap-4 border-b border-subtle py-3">
          <div className="grow wrap-anywhere">
            <h3 className="font-medium">{app.name}</h3>
            <p className="text-secondary">
              {t(app.grant_type === "authorization_code" ? "integrations.user_token" : "integrations.bot_token")} ·{" "}
              {app.scopes.join(", ")}
            </p>
          </div>
          <Button
            size="md"
            stretch="auto"
            variant="secondary"
            disabled={busy || creating || !!credentials}
            label={t("delete")}
            onClick={() => {
              if (window.confirm(t("integrations.delete_app"))) void run(() => service.deleteApplication(url, app.id));
            }}
          />
        </div>
      ))}
    </>
  );
}

export default function WorkspaceIntegrationsPage({ params: { workspaceSlug } }: Route.ComponentProps) {
  const { t } = useTranslation();
  return (
    <SettingsContentWrapper header={<SettingsPageHeader leftItem={<h1>{t("integrations.integrations")}</h1>} />}>
      <div className="mx-auto flex max-w-3xl flex-col gap-4 p-6 text-13">
        <h2 className="text-h5-medium">{t("workspace_settings.settings.applications.your_apps")}</h2>
        <Applications key={workspaceSlug} slug={workspaceSlug} />
      </div>
    </SettingsContentWrapper>
  );
}
