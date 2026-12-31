# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path
from oauth2_provider.views import TokenView

from plane.ext.views.oauth_provider import AppInstallationDetailView, AuthorizeAppView

urlpatterns = [
    path("authorize-app/", AuthorizeAppView.as_view(), name="authorize-app"),
    path("token/", TokenView.as_view(), name="oauth-token"),
    path("app-installation/", AppInstallationDetailView.as_view(), name="app-installation"),
]
