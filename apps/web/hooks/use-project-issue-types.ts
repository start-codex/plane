/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import type { TIssueType } from "@/services/issue";
import { IssueTypeService } from "@/services/issue";

const issueTypeService = new IssueTypeService();
const issueTypesCache = new Map<string, TIssueType[]>();
const issueTypesRequests = new Map<string, Promise<TIssueType[]>>();

const getCacheKey = (workspaceSlug: string, projectId: string) => `${workspaceSlug}:${projectId}`;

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

    const cachedTypes = issueTypesCache.get(cacheKey);
    if (cachedTypes) {
      setIssueTypes(cachedTypes);
      return;
    }

    let isMounted = true;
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

    return () => {
      isMounted = false;
    };
  }, [cacheKey, projectId, workspaceSlug]);

  return issueTypes;
};
