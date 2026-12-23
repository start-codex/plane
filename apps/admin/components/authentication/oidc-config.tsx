/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useTranslation } from "@plane/i18n";
// icons
import { PreferencesOutline } from "@makeplane/propel/icons";
// plane internal packages
import { AnchorButton } from "@makeplane/propel/components/anchor-button";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { Switch } from "@makeplane/propel/components/switch";
import type { TInstanceAuthenticationMethodKeys } from "@plane/types";
// hooks
import { useInstance } from "@/hooks/store";

type Props = {
  disabled: boolean;
  updateConfig: (key: TInstanceAuthenticationMethodKeys, value: string) => void;
};

export const OidcConfiguration = observer(function OidcConfiguration(props: Props) {
  const { disabled, updateConfig } = props;
  const { t } = useTranslation();
  const { formattedConfig } = useInstance();
  const oidcConfig = formattedConfig?.IS_OIDC_ENABLED ?? "";
  const oidcConfigured =
    !!formattedConfig?.OIDC_PROVIDER_NAME &&
    !!formattedConfig?.OIDC_ISSUER_URL &&
    !!formattedConfig?.OIDC_CLIENT_ID &&
    !!formattedConfig?.OIDC_CLIENT_SECRET;

  return oidcConfigured ? (
    <div className="flex items-center gap-4">
      <AnchorButton
        variant="primary"
        size="sm"
        render={<Link href="/authentication/oidc" />}
        label={t("instance_oidc.edit")}
      />
      <Switch
        checked={parseInt(oidcConfig) === 1}
        onCheckedChange={() => updateConfig("IS_OIDC_ENABLED", parseInt(oidcConfig) === 1 ? "0" : "1")}
        size="sm"
        aria-label={t("instance_oidc.name")}
        disabled={disabled}
      />
    </div>
  ) : (
    <Button
      variant="secondary"
      size="sm"
      stretch="auto"
      nativeButton={false}
      render={<Link href="/authentication/oidc" />}
      icon={<Icon icon={PreferencesOutline} tint="tertiary" />}
      label={t("instance_oidc.configure")}
    />
  );
});
