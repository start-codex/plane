/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TStateGroups } from "../state";

export type TProjectAutomationAction =
  | { type: "assign_label"; label_id: string }
  | { type: "assign_to"; assignee_id: string };

export interface IProjectAutomation {
  id: string;
  project_id: string;
  workspace_id: string;
  name: string;
  is_active: boolean;
  trigger_type: "issue_state_group_changed";
  trigger_config: { to_state_group: TStateGroups };
  actions: TProjectAutomationAction[];
  created_at: string;
  updated_at: string;
}
