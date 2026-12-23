/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TWorkspaceGiteaConfig = {
  id: string;
  base_url: string;
  // Only present in the response right after creation or secret
  // regeneration; a plain GET never includes it.
  webhook_secret?: string;
  is_enabled: boolean;
  webhook_url: string;
};

export type TWorkspaceGiteaConfigPayload = {
  base_url?: string;
  is_enabled?: boolean;
  regenerate_secret?: boolean;
};

export class GiteaService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchConfig(workspaceSlug: string): Promise<TWorkspaceGiteaConfig> {
    return this.get(`/api/workspaces/${workspaceSlug}/gitea-config/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async saveConfig(workspaceSlug: string, data: TWorkspaceGiteaConfigPayload): Promise<TWorkspaceGiteaConfig> {
    return this.post(`/api/workspaces/${workspaceSlug}/gitea-config/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
