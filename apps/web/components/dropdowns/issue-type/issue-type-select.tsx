/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useMemo } from "react";
// plane imports
import { IssueTypeSelect as IssueTypeSelectBlock } from "@plane/blocks/property-select";
import type { IssueTypeOption, IssueTypeSelectProps as IssueTypeSelectBlockProps } from "@plane/blocks/property-select";
import type { SelectTooltip, SelectVariant } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
// hooks
import { useProjectIssueTypes } from "@/hooks/use-project-issue-types";

type IssueTypeSelectWebProps = {
  workspaceSlug?: string;
  projectId?: string | null;
  value: string | null | undefined;
  onChange: (typeId: string) => void;
  variant: SelectVariant;
  disabled?: boolean;
  className?: string;
  tooltip?: SelectTooltip;
  testId?: string;
  tabIndex?: number;
};

export function IssueTypeSelect(props: IssueTypeSelectWebProps) {
  const { workspaceSlug, projectId, value, onChange, variant, disabled, className, tooltip, testId, tabIndex } = props;
  const { t } = useTranslation();
  const issueTypes = useProjectIssueTypes(workspaceSlug, projectId ?? undefined);

  const options = useMemo<IssueTypeOption[]>(
    () =>
      issueTypes?.map((issueType) => ({
        id: issueType.id,
        name: issueType.name,
        logo_props: issueType.logo_props,
      })) ?? [],
    [issueTypes]
  );
  const selected = options.find((issueType) => issueType.id === value) ?? null;
  const getValues = useCallback(() => options, [options]);

  if (!issueTypes?.length) return null;

  const blockProps: IssueTypeSelectBlockProps = {
    getValues,
    value: selected,
    onChange,
    variant,
    disabled,
    placeholder: t("issue.display.properties.issue_type"),
    className,
    tooltip,
    testId,
    tabIndex,
  };

  return <IssueTypeSelectBlock {...blockProps} />;
}
