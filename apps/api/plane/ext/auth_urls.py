# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Fork authentication endpoints, mounted under /auth/ alongside
# plane.authentication.urls.

from django.urls import include, path

urlpatterns = [path("o/", include("plane.ext.oauth_urls"))]
