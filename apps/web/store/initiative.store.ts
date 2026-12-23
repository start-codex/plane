/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { action, makeObservable, observable, runInAction } from "mobx";
import type { TLoader, IInitiative, TInitiativePayload } from "@plane/types";
import { InitiativeService } from "@/services/initiative.service";

export interface IInitiativeStore {
  loader: TLoader;
  initiativeMap: Record<string, IInitiative>;
  workspaceInitiativeIds: Record<string, string[]>;
  getInitiativeById: (initiativeId: string | undefined) => IInitiative | undefined;
  fetchWorkspaceInitiatives: (workspaceSlug: string) => Promise<IInitiative[]>;
  fetchInitiative: (workspaceSlug: string, initiativeId: string) => Promise<IInitiative>;
  createInitiative: (workspaceSlug: string, data: TInitiativePayload) => Promise<IInitiative>;
  updateInitiative: (
    workspaceSlug: string,
    initiativeId: string,
    data: Partial<TInitiativePayload>
  ) => Promise<IInitiative>;
  deleteInitiative: (workspaceSlug: string, initiativeId: string) => Promise<void>;
  attachProject: (workspaceSlug: string, initiativeId: string, projectId: string) => Promise<IInitiative>;
  detachProject: (workspaceSlug: string, initiativeId: string, projectId: string) => Promise<void>;
}

export class InitiativeStore implements IInitiativeStore {
  loader: TLoader = "init-loader";
  initiativeMap: Record<string, IInitiative> = {};
  workspaceInitiativeIds: Record<string, string[]> = {};
  initiativeService: InitiativeService;

  constructor() {
    makeObservable(this, {
      loader: observable.ref,
      initiativeMap: observable,
      workspaceInitiativeIds: observable,
      fetchWorkspaceInitiatives: action,
      fetchInitiative: action,
      createInitiative: action,
      updateInitiative: action,
      deleteInitiative: action,
      attachProject: action,
      detachProject: action,
    });
    this.initiativeService = new InitiativeService();
  }

  getInitiativeById = (initiativeId: string | undefined) =>
    initiativeId ? this.initiativeMap[initiativeId] : undefined;

  fetchWorkspaceInitiatives = async (workspaceSlug: string) => {
    this.loader = "init-loader";
    const response = await this.initiativeService.getInitiatives(workspaceSlug);
    const initiatives = response.results ?? [];
    runInAction(() => {
      initiatives.forEach((initiative) => {
        this.initiativeMap[initiative.id] = initiative;
      });
      this.workspaceInitiativeIds[workspaceSlug] = initiatives.map((initiative) => initiative.id);
      this.loader = "loaded";
    });
    return initiatives;
  };

  fetchInitiative = async (workspaceSlug: string, initiativeId: string) => {
    const initiative = await this.initiativeService.getInitiative(workspaceSlug, initiativeId);
    runInAction(() => {
      this.initiativeMap[initiative.id] = initiative;
      this.loader = "loaded";
    });
    return initiative;
  };

  createInitiative = async (workspaceSlug: string, data: TInitiativePayload) => {
    const initiative = await this.initiativeService.createInitiative(workspaceSlug, data);
    runInAction(() => {
      this.initiativeMap[initiative.id] = initiative;
      this.workspaceInitiativeIds[workspaceSlug] = [
        initiative.id,
        ...(this.workspaceInitiativeIds[workspaceSlug] ?? []),
      ];
    });
    return initiative;
  };

  updateInitiative = async (workspaceSlug: string, initiativeId: string, data: Partial<TInitiativePayload>) => {
    const initiative = await this.initiativeService.updateInitiative(workspaceSlug, initiativeId, data);
    runInAction(() => {
      this.initiativeMap[initiative.id] = initiative;
    });
    return initiative;
  };

  deleteInitiative = async (workspaceSlug: string, initiativeId: string) => {
    await this.initiativeService.deleteInitiative(workspaceSlug, initiativeId);
    runInAction(() => {
      delete this.initiativeMap[initiativeId];
      this.workspaceInitiativeIds[workspaceSlug] = (this.workspaceInitiativeIds[workspaceSlug] ?? []).filter(
        (id) => id !== initiativeId
      );
    });
  };

  attachProject = async (workspaceSlug: string, initiativeId: string, projectId: string) => {
    const initiative = await this.initiativeService.attachProject(workspaceSlug, initiativeId, projectId);
    runInAction(() => {
      this.initiativeMap[initiative.id] = initiative;
    });
    return initiative;
  };

  detachProject = async (workspaceSlug: string, initiativeId: string, projectId: string) => {
    await this.initiativeService.detachProject(workspaceSlug, initiativeId, projectId);
    await this.fetchInitiative(workspaceSlug, initiativeId);
  };
}
