# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views import ProjectAutomationDetailAPIEndpoint, ProjectAutomationListCreateAPIEndpoint


urlpatterns = [
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/automations/",
        ProjectAutomationListCreateAPIEndpoint.as_view(http_method_names=["get", "post"]),
        name="project-automations",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/automations/<uuid:pk>/",
        ProjectAutomationDetailAPIEndpoint.as_view(http_method_names=["get", "patch", "delete"]),
        name="project-automation-detail",
    ),
]
