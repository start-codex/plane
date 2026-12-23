/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// plane internal packages
import { API_BASE_URL } from "@plane/constants";
import type { IFormattedInstanceConfiguration, TInstanceOidcAuthenticationConfigurationKeys } from "@plane/types";
// components
import type { TControllerInputFormField } from "@/components/common/controller-input";
import type { TControllerSwitchFormField } from "@/components/common/controller-switch";
import type { TCopyField } from "@/components/common/copy-field";
import { OAuthProviderForm } from "@/components/authentication/oauth-provider-form";
// hooks
import { useOAuthProviderConfigForm } from "@/hooks/use-oauth-provider-config-form";

type Props = {
  config: IFormattedInstanceConfiguration;
};

type OidcConfigFormValues = Record<TInstanceOidcAuthenticationConfigurationKeys, string>;

export function InstanceOidcConfigForm(props: Props) {
  const { config } = props;
  const { t } = useTranslation();
  const OIDC_FORM_SWITCH_FIELD: TControllerSwitchFormField<OidcConfigFormValues> = {
    name: "ENABLE_OIDC_SYNC",
    label: t("instance_oidc.name"),
  };
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<OidcConfigFormValues>("OIDC", {
    OIDC_PROVIDER_NAME: config["OIDC_PROVIDER_NAME"] || "SSO",
    OIDC_ISSUER_URL: config["OIDC_ISSUER_URL"],
    OIDC_CLIENT_ID: config["OIDC_CLIENT_ID"],
    OIDC_CLIENT_SECRET: config["OIDC_CLIENT_SECRET"],
    ENABLE_OIDC_SYNC: config["ENABLE_OIDC_SYNC"] || "0",
  });
  const originURL = API_BASE_URL || (typeof window !== "undefined" ? window.location.origin : "");

  const OIDC_FORM_FIELDS: TControllerInputFormField<OidcConfigFormValues>[] = [
    {
      key: "OIDC_PROVIDER_NAME",
      type: "text",
      label: t("instance_oidc.provider_name"),
      description: t("integration.provider_form.name_description"),
      placeholder: t("integration.provider_form.name_placeholder"),
      error: Boolean(errors.OIDC_PROVIDER_NAME),
      required: true,
    },
    {
      key: "OIDC_ISSUER_URL",
      type: "text",
      label: t("instance_oidc.issuer_url"),
      description: t("integration.provider_form.issuer_description"),
      placeholder: t("integration.provider_form.issuer_placeholder"),
      error: Boolean(errors.OIDC_ISSUER_URL),
      required: true,
    },
    {
      key: "OIDC_CLIENT_ID",
      type: "text",
      label: t("instance_oidc.client_id"),
      placeholder: "",
      error: Boolean(errors.OIDC_CLIENT_ID),
      required: true,
    },
    {
      key: "OIDC_CLIENT_SECRET",
      type: "password",
      label: t("instance_oidc.client_secret"),
      placeholder: "",
      error: Boolean(errors.OIDC_CLIENT_SECRET),
      required: true,
    },
  ];

  const OIDC_SERVICE_FIELDS: TCopyField[] = [
    {
      key: "Callback_URI",
      label: t("instance_oidc.callback_uri"),
      url: `${originURL}/auth/oidc/callback/`,
      description: t("instance_oidc.callback_description"),
    },
  ];

  return (
    <OAuthProviderForm
      providerName={t("instance_oidc.name")}
      control={control}
      formFields={OIDC_FORM_FIELDS}
      switchField={OIDC_FORM_SWITCH_FIELD}
      onSave={onSave}
      serviceDetails={OIDC_SERVICE_FIELDS}
    />
  );
}
