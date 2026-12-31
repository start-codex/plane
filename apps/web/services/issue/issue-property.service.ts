/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export const propertyTypes = ["text", "number", "date", "boolean", "select", "multi_select", "member"] as const;
export type PropertyType = (typeof propertyTypes)[number];
export type PropertyOption = { id: string; name: string; sort_order?: number };
export type PropertyInput = {
  name: string;
  property_type: PropertyType;
  is_required: boolean;
  sort_order?: number;
  options?: (Omit<PropertyOption, "id"> & { id?: string })[];
};
export type IssueProperty = Omit<PropertyInput, "options"> & {
  id: string;
  options: PropertyOption[];
  sort_order: number;
};
export type PropertyValues = Record<string, (string | number | boolean)[]>;

export class IssuePropertyService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }
  propertiesUrl(slug: string, project: string, type: string) {
    return `/api/workspaces/${slug}/projects/${project}/issue-types/${type}/properties/`;
  }
  valuesUrl(slug: string, project: string, issue: string) {
    return `/api/workspaces/${slug}/projects/${project}/issues/${issue}/property-values/`;
  }
  async list(url: string): Promise<IssueProperty[]> {
    return (await this.get(url)).data;
  }
  async create(url: string, input: PropertyInput): Promise<IssueProperty> {
    return (await this.post(url, input)).data;
  }
  async update(url: string, id: string, input: Partial<Omit<PropertyInput, "property_type">>): Promise<IssueProperty> {
    return (await this.patch(`${url}${id}/`, input)).data;
  }
  async remove(url: string, id: string) {
    await this.delete(`${url}${id}/`);
  }
  async readValues(url: string): Promise<PropertyValues> {
    return (await this.get(url)).data;
  }
  async replaceValues(url: string, values: PropertyValues): Promise<PropertyValues> {
    return (await this.post(url, values)).data;
  }
}
export const propertyService = new IssuePropertyService();
