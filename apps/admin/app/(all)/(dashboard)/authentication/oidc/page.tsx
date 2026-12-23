/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { useTranslation } from "@plane/i18n";
// plane internal packages
import { KeyOutline } from "@makeplane/propel/icons";
import { Switch } from "@makeplane/propel/components/switch";
// components
import { AuthenticationMethodCard } from "@/components/authentication/authentication-method-card";
import { PageWrapper } from "@/components/common/page-wrapper";
import { Skeleton } from "@plane/blocks/skeleton";
import { setPromiseToast } from "@plane/blocks/toast";
// hooks
import { useInstance } from "@/hooks/store";
// types
import type { Route } from "./+types/page";
// local
import { InstanceOidcConfigForm } from "./form";

const InstanceOidcAuthenticationPage = observer(function InstanceOidcAuthenticationPage() {
  const { t } = useTranslation();
  const { fetchInstanceConfigurations, formattedConfig, updateInstanceConfigurations } = useInstance();
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const enableOidcConfig = formattedConfig?.IS_OIDC_ENABLED ?? "";
  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  const updateConfig = async (key: "IS_OIDC_ENABLED", value: string) => {
    setIsSubmitting(true);
    const updateConfigPromise = updateInstanceConfigurations({ [key]: value });
    setPromiseToast(updateConfigPromise, {
      loading: t("auth.sso.providers.form_action_buttons.saving"),
      success: {
        title: t("auth.sso.providers.oidc.configure.toast.success_title"),
        message: () => t("auth.sso.providers.oidc.configure.toast.update_success_message"),
      },
      error: {
        title: t("auth.sso.providers.oidc.configure.toast.error_title"),
        message: () => t("auth.sso.providers.oidc.configure.toast.error_message"),
      },
    });
    await updateConfigPromise
      .then(() => setIsSubmitting(false))
      .catch((err) => {
        console.error(err);
        setIsSubmitting(false);
      });
  };

  const isOidcEnabled = enableOidcConfig === "1";

  return (
    <PageWrapper
      customHeader={
        <AuthenticationMethodCard
          name={t("instance_oidc.name")}
          description={t("instance_oidc.description")}
          icon={<KeyOutline className="h-6 w-6 p-0.5 text-tertiary" />}
          config={
            <Switch
              aria-label={t("instance_oidc.enable")}
              checked={isOidcEnabled}
              onCheckedChange={() => void updateConfig("IS_OIDC_ENABLED", isOidcEnabled ? "0" : "1")}
              size="sm"
              disabled={isSubmitting || !formattedConfig}
            />
          }
          disabled={isSubmitting || !formattedConfig}
          withBorder={false}
        />
      }
    >
      {formattedConfig ? (
        <InstanceOidcConfigForm config={formattedConfig} />
      ) : (
        <Skeleton className="space-y-8">
          <Skeleton.Item height="50px" width="25%" />
          <Skeleton.Item height="50px" />
          <Skeleton.Item height="50px" />
          <Skeleton.Item height="50px" />
          <Skeleton.Item height="50px" width="50%" />
        </Skeleton>
      )}
    </PageWrapper>
  );
});

// i18n-ignore: Browser metadata follows the existing admin authentication page convention.
export const meta: Route.MetaFunction = () => [{ title: "OIDC Authentication - God Mode" }];

export default InstanceOidcAuthenticationPage;
