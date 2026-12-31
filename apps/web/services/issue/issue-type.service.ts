/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { TLogoProps } from "@plane/types";
import { APIService } from "@/services/api.service";

export type TIssueType = {
  id: string;
  name: string;
  is_epic: boolean;
  is_default: boolean;
  is_active: boolean;
  description: string;
  logo_props: TLogoProps | null | undefined;
};

export class IssueTypeService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getProjectIssueTypes(workspaceSlug: string, projectId: string, isEpic = false): Promise<TIssueType[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issue-types/`, {
      params: isEpic ? { is_epic: true } : undefined,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async setDefaultIssueType(workspaceSlug: string, projectId: string, issueTypeId: string): Promise<TIssueType> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issue-types/${issueTypeId}/set-default/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
