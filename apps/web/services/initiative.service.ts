/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { IInitiative, IInitiativesResponse, TInitiativePayload } from "@plane/types";
import { APIService } from "@/services/api.service";

export class InitiativeService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async getInitiatives(workspaceSlug: string): Promise<IInitiativesResponse> {
    return this.get(`/api/workspaces/${workspaceSlug}/initiatives/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async getInitiative(workspaceSlug: string, initiativeId: string): Promise<IInitiative> {
    return this.get(`/api/workspaces/${workspaceSlug}/initiatives/${initiativeId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createInitiative(workspaceSlug: string, data: TInitiativePayload): Promise<IInitiative> {
    return this.post(`/api/workspaces/${workspaceSlug}/initiatives/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateInitiative(workspaceSlug: string, initiativeId: string, data: Partial<TInitiativePayload>) {
    return this.patch(`/api/workspaces/${workspaceSlug}/initiatives/${initiativeId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteInitiative(workspaceSlug: string, initiativeId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/initiatives/${initiativeId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async attachProject(workspaceSlug: string, initiativeId: string, projectId: string): Promise<IInitiative> {
    return this.post(`/api/workspaces/${workspaceSlug}/initiatives/${initiativeId}/projects/`, {
      project_id: projectId,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async detachProject(workspaceSlug: string, initiativeId: string, projectId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/initiatives/${initiativeId}/projects/${projectId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
