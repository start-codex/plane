# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

from django.db import models
from oauth2_provider.models import AbstractApplication


class Application(AbstractApplication):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("db.Workspace", related_name="oauth_applications", on_delete=models.CASCADE)
    setup_url = models.URLField(blank=True)
    webhook_url = models.URLField(blank=True)
    enable_app_mentions = models.BooleanField(default=False)
    scopes = models.JSONField(default=list)
