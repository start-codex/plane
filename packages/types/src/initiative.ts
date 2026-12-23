/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IProjectLite } from "./project";

export type TInitiativeStatus = "planned" | "in-progress" | "completed" | "cancelled";

export interface IInitiativeProject extends IProjectLite {
  total_issues: number;
  completed_issues: number;
}

export interface IInitiative {
  id: string;
  workspace: string;
  name: string;
  description: string;
  lead: string | null;
  start_date: string | null;
  end_date: string | null;
  status: TInitiativeStatus;
  projects: IInitiativeProject[];
  created_at?: string;
  updated_at?: string;
}

export type TInitiativePayload = Pick<
  IInitiative,
  "name" | "description" | "lead" | "start_date" | "end_date" | "status"
>;

export interface IInitiativesResponse {
  results: IInitiative[];
  total_results?: number;
}
