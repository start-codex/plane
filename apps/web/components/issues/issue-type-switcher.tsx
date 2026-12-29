/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// store hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { IssueTypeSelect } from "@/components/dropdowns/issue-type/issue-type-select";
// components
import { IssueIdentifier } from "@/components/issues/issue-detail/issue-identifier";

export type TIssueTypeSwitcherProps = {
  issueId: string;
  disabled: boolean;
};

export const IssueTypeSwitcher = observer(function IssueTypeSwitcher(props: TIssueTypeSwitcherProps) {
  const { issueId, disabled } = props;
  const { workspaceSlug } = useParams();
  // store hooks
  const {
    issue: { getIssueById },
    updateIssue,
  } = useIssueDetail();
  // derived values
  const issue = getIssueById(issueId);

  if (!issue || !issue.project_id) return <></>;
  const projectId = issue.project_id;

  return (
    <div className="flex items-center gap-1">
      <IssueTypeSelect
        workspaceSlug={workspaceSlug?.toString()}
        projectId={projectId}
        value={issue.type_id}
        disabled={disabled}
        variant="icon-sm"
        onChange={(typeId) => {
          if (!workspaceSlug) return;
          void updateIssue(workspaceSlug.toString(), projectId, issue.id, { type_id: typeId });
        }}
      />
      <IssueIdentifier issueId={issueId} projectId={projectId} size="md" enableClickToCopyIdentifier />
    </div>
  );
});
