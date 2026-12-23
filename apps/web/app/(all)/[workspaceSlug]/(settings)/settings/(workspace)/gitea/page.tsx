/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";

import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { CopyOutline, HideOutline, ShowOutline } from "@makeplane/propel/icons";
import { Button } from "@makeplane/propel/components/button";
import { FieldLabel } from "@makeplane/propel/elements/field";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Input, InputGroup } from "@makeplane/propel/components/input";
import { setToast } from "@plane/blocks/toast";
import { copyTextToClipboard } from "@plane/utils";
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { useUserPermissions } from "@/hooks/store/user";
import { GiteaService } from "@/services/gitea.service";
import type { TWorkspaceGiteaConfig } from "@/services/gitea.service";
import type { Route } from "./+types/page";
import { GiteaWorkspaceSettingsHeader } from "./header";

const giteaService = new GiteaService();

type GiteaWebhookSecretFieldProps = {
  config: TWorkspaceGiteaConfig | undefined;
  revealedSecret: string | undefined;
  isSecretVisible: boolean;
  onToggleVisible: () => void;
  onCopy: (value: string, message: string) => void;
};

function GiteaWebhookSecretField({
  config,
  revealedSecret,
  isSecretVisible,
  onToggleVisible,
  onCopy,
}: GiteaWebhookSecretFieldProps) {
  const { t } = useTranslation();
  return (
    <InputGroup size="lg">
      <Input
        id="gitea-webhook-secret"
        size="lg"
        readOnly
        type={isSecretVisible ? "text" : "password"}
        value={revealedSecret ?? ""}
        placeholder={!revealedSecret && config ? "•".repeat(30) : undefined}
      />
      {revealedSecret && (
        <>
          <IconButton
            type="button"
            variant="ghost"
            size="sm"
            aria-label={t(
              isSecretVisible
                ? "workspace_settings.settings.gitea.hide_secret"
                : "workspace_settings.settings.gitea.show_secret"
            )}
            icon={isSecretVisible ? <HideOutline className="size-4" /> : <ShowOutline className="size-4" />}
            onClick={onToggleVisible}
          />
          <IconButton
            type="button"
            variant="ghost"
            size="sm"
            aria-label={t("workspace_settings.settings.gitea.copy")}
            icon={<CopyOutline className="size-4" />}
            onClick={() => onCopy(revealedSecret, t("workspace_settings.settings.gitea.toasts.copied"))}
          />
        </>
      )}
    </InputGroup>
  );
}

function GiteaSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { t } = useTranslation();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const [baseUrl, setBaseUrl] = useState("");
  const [isSecretVisible, setIsSecretVisible] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  // webhook_secret only ever arrives in a create/regenerate response, never
  // from a plain GET, so it is kept out of the SWR cache and held here only
  // for the lifetime of this page.
  const [revealedSecret, setRevealedSecret] = useState<string | undefined>(undefined);
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const { data: config, mutate } = useSWR<TWorkspaceGiteaConfig | undefined>(
    isAdmin ? `WORKSPACE_GITEA_CONFIG_${workspaceSlug}` : null,
    async () => {
      try {
        return await giteaService.fetchConfig(workspaceSlug);
      } catch (error: unknown) {
        const responseError = error as { detail?: string };
        if (responseError?.detail) throw error;
        return undefined;
      }
    }
  );

  useEffect(() => {
    if (config?.base_url) setBaseUrl(config.base_url);
  }, [config?.base_url]);

  const saveConfig = async (regenerateSecret = false) => {
    setIsSaving(true);
    try {
      const { webhook_secret, ...savedConfig } = await giteaService.saveConfig(workspaceSlug, {
        base_url: baseUrl,
        regenerate_secret: regenerateSecret,
      });
      await mutate(savedConfig, false);
      if (webhook_secret) {
        setRevealedSecret(webhook_secret);
        setIsSecretVisible(true);
      } else {
        setRevealedSecret(undefined);
        setIsSecretVisible(false);
      }
      setToast({ type: "success", title: t("workspace_settings.settings.gitea.toasts.saved") });
    } catch {
      setToast({ type: "error", title: t("workspace_settings.settings.gitea.toasts.error") });
    } finally {
      setIsSaving(false);
    }
  };

  const copyValue = async (value: string, message: string) => {
    await copyTextToClipboard(value);
    setToast({ type: "success", title: message });
  };

  if (workspaceUserInfo && !isAdmin) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<GiteaWorkspaceSettingsHeader />}>
      <PageHead title={t("workspace_settings.settings.gitea.title")} />
      <div className="flex w-full flex-col gap-y-7">
        <SettingsHeading
          title={t("workspace_settings.settings.gitea.heading")}
          description={t("workspace_settings.settings.gitea.description")}
        />
        <div className="flex max-w-2xl flex-col gap-y-6">
          <div className="flex flex-col gap-y-2">
            <FieldLabel size="lg" inset={false} htmlFor="gitea-base-url">
              {t("workspace_settings.settings.gitea.base_url")}
            </FieldLabel>
            <Input
              id="gitea-base-url"
              size="lg"
              value={baseUrl}
              onChange={(event) => setBaseUrl(event.target.value)}
              placeholder={t("workspace_settings.settings.gitea.base_url_placeholder")}
            />
          </div>
          <div className="flex flex-col gap-y-2">
            <FieldLabel size="lg" inset={false} htmlFor="gitea-webhook-url">
              {t("workspace_settings.settings.gitea.webhook_url")}
            </FieldLabel>
            <InputGroup size="lg">
              <Input id="gitea-webhook-url" size="lg" readOnly value={config?.webhook_url ?? ""} />
              {config?.webhook_url && (
                <IconButton
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={t("workspace_settings.settings.gitea.copy")}
                  icon={<CopyOutline className="size-4" />}
                  onClick={() =>
                    void copyValue(config.webhook_url, t("workspace_settings.settings.gitea.toasts.copied"))
                  }
                />
              )}
            </InputGroup>
          </div>
          <div className="flex flex-col gap-y-2">
            <FieldLabel size="lg" inset={false} htmlFor="gitea-webhook-secret">
              {t("workspace_settings.settings.gitea.webhook_secret")}
            </FieldLabel>
            <GiteaWebhookSecretField
              config={config}
              revealedSecret={revealedSecret}
              isSecretVisible={isSecretVisible}
              onToggleVisible={() => setIsSecretVisible((visible) => !visible)}
              onCopy={(value, message) => void copyValue(value, message)}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="primary"
              size="md"
              stretch="auto"
              disabled={isSaving || !baseUrl}
              label={t("workspace_settings.settings.gitea.save")}
              onClick={() => void saveConfig()}
            />
            <Button
              type="button"
              variant="secondary"
              size="md"
              stretch="auto"
              disabled={isSaving || !baseUrl}
              label={t(
                config
                  ? "workspace_settings.settings.gitea.regenerate_secret"
                  : "workspace_settings.settings.gitea.generate_secret"
              )}
              onClick={() => void saveConfig(true)}
            />
          </div>
        </div>
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(GiteaSettingsPage);
