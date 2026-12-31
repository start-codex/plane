/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { DiamondOutline } from "@makeplane/propel/icons";
import { Logo } from "../emoji-icon-picker/logo";
import type { TLogoProps } from "@plane/types";
import { Select } from "../select/select";
import type { SelectTooltip, SelectVariant } from "../select/types";

export type IssueTypeOption = {
  id: string;
  name: string;
  logo_props?: TLogoProps | null;
};

export type IssueTypeSelectProps = {
  getValues: () => IssueTypeOption[];
  value: IssueTypeOption | null;
  onChange: (id: string) => void;
  variant: SelectVariant;
  disabled?: boolean;
  placeholder?: string;
  onClose?: () => void;
  className?: string;
  tooltip?: SelectTooltip;
  testId?: string;
  tabIndex?: number;
};

const getLogo = (issueType: IssueTypeOption, size: number) =>
  issueType.logo_props?.in_use ? <Logo logo={issueType.logo_props} size={size} /> : undefined;

export function IssueTypeSelect(props: IssueTypeSelectProps) {
  const {
    getValues,
    value,
    onChange,
    variant,
    disabled = false,
    placeholder = "",
    onClose,
    className,
    tooltip,
    testId,
    tabIndex,
  } = props;

  return (
    <Select<IssueTypeOption>
      getValues={getValues}
      value={value}
      onChange={onChange}
      disabled={disabled}
      placeholder={placeholder}
      showSearch={false}
      onClose={onClose}
      pinSelected={false}
      getOptionValue={(issueType) => issueType.id}
      getOptionLabel={(issueType) => issueType.name}
      getOptionIcon={(issueType) => getLogo(issueType, 16)}
    >
      <Select.Trigger<IssueTypeOption>
        disabled={disabled}
        variant={variant}
        tabIndex={tabIndex}
        className={className}
        data-testid={testId}
        prependIcon={(issueTypes) => {
          const issueType = issueTypes[0];
          return (issueType ? getLogo(issueType, 14) : undefined) ?? <DiamondOutline className="size-3.5" />;
        }}
        label={(issueTypes) => issueTypes[0]?.name ?? placeholder}
        tooltip={tooltip}
      >
        {(issueTypes) => {
          const issueType = issueTypes[0];
          return <span className="min-w-0 grow truncate text-left">{issueType?.name ?? placeholder}</span>;
        }}
      </Select.Trigger>
    </Select>
  );
}
