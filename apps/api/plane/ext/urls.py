# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Fork API endpoints, mounted under /api/ alongside plane.app.urls.
# Feature URL modules are appended here as they land.

from django.urls import path

from plane.ext.views import IssuePropertyValueEndpoint, IssuePropertyViewSet

from plane.ext.views.oauth_provider import AppInstallationDeleteView, OAuthApplicationViewSet

urlpatterns = [
    path(
        "workspaces/<str:slug>/app-installations/<uuid:app_installation_id>/",
        AppInstallationDeleteView.as_view(),
    ),
    path("workspaces/<str:slug>/applications/", OAuthApplicationViewSet.as_view({"get": "list", "post": "create"})),
    path(
        "workspaces/<str:slug>/applications/<uuid:pk>/",
        OAuthApplicationViewSet.as_view({"get": "retrieve", "delete": "destroy"}),
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issue-types/<uuid:type_id>/properties/",
        IssuePropertyViewSet.as_view({"get": "list", "post": "create"}),
        name="ext-issue-type-properties",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issue-types/<uuid:type_id>/properties/<uuid:pk>/",
        IssuePropertyViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="ext-issue-type-property",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/property-values/",
        IssuePropertyValueEndpoint.as_view(),
        name="ext-issue-property-values",
    ),
]
