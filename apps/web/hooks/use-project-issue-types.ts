/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import type { TIssueType } from "@/services/issue";
import { IssueTypeService } from "@/services/issue";

export const issueTypeService = new IssueTypeService();
const issueTypesCache = new Map<string, TIssueType[]>();
const issueTypesRequests = new Map<string, Promise<TIssueType[]>>();
const issueTypesListeners = new Map<string, Set<() => void>>();

const getCacheKey = (workspaceSlug: string, projectId: string) => `${workspaceSlug}:${projectId}`;

/** Clears the cached issue types for a project and notifies every mounted
 *  useProjectIssueTypes instance watching it, so they refetch immediately
 *  (used after an action that changes the data, such as setting a default type). */
export const invalidateProjectIssueTypes = (workspaceSlug: string, projectId: string) => {
  const cacheKey = getCacheKey(workspaceSlug, projectId);
  issueTypesCache.delete(cacheKey);
  issueTypesRequests.delete(cacheKey);
  issueTypesListeners.get(cacheKey)?.forEach((listener) => listener());
};

const fetchProjectIssueTypes = (workspaceSlug: string, projectId: string) => {
  const cacheKey = getCacheKey(workspaceSlug, projectId);
  const cachedRequest = issueTypesRequests.get(cacheKey);
  if (cachedRequest) return cachedRequest;

  const request = issueTypeService.getProjectIssueTypes(workspaceSlug, projectId);
  issueTypesRequests.set(cacheKey, request);
  request.then(
    (types) => {
      issueTypesCache.set(cacheKey, types);
      issueTypesRequests.delete(cacheKey);
      return types;
    },
    () => {
      issueTypesRequests.delete(cacheKey);
      return undefined;
    }
  );
  return request;
};

export const useProjectIssueTypes = (workspaceSlug?: string, projectId?: string) => {
  const cacheKey = workspaceSlug && projectId ? getCacheKey(workspaceSlug, projectId) : undefined;
  const [issueTypes, setIssueTypes] = useState<TIssueType[] | undefined>(() =>
    cacheKey ? issueTypesCache.get(cacheKey) : undefined
  );

  useEffect(() => {
    if (!workspaceSlug || !projectId || !cacheKey) {
      setIssueTypes(undefined);
      return;
    }

    let isMounted = true;
    const load = (force: boolean) => {
      const cachedTypes = !force ? issueTypesCache.get(cacheKey) : undefined;
      if (cachedTypes) {
        setIssueTypes(cachedTypes);
        return;
      }
      setIssueTypes(undefined);
      fetchProjectIssueTypes(workspaceSlug, projectId).then(
        (types) => {
          if (isMounted) setIssueTypes(types);
          return types;
        },
        () => {
          if (isMounted) setIssueTypes(undefined);
          return undefined;
        }
      );
    };

    load(false);

    const onInvalidate = () => load(true);
    const listeners = issueTypesListeners.get(cacheKey) ?? new Set();
    listeners.add(onInvalidate);
    issueTypesListeners.set(cacheKey, listeners);

    return () => {
      isMounted = false;
      listeners.delete(onInvalidate);
    };
  }, [cacheKey, projectId, workspaceSlug]);

  return issueTypes;
};
