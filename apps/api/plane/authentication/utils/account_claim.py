# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import transaction
from oauth2_provider.models import get_access_token_model, get_grant_model, get_refresh_token_model

from plane.db.models import APIToken, Session, User, WorkspaceMember
from plane.ext.models import AppInstallation, Application


def _deactivate_bots(bots):
    WorkspaceMember.objects.filter(member__in=bots).update(is_active=False)
    bots.update(is_active=False)


@transaction.atomic
def end_unverified_access(user):
    """End every session, API token, OAuth2 credential and OAuth2 app/installation of an
    account whose mailbox was just proven for the first time.

    Anyone can sign up with a password for an email they don't own, so whatever access existed while
    the account was unverified may belong to someone else. Call it after the new password is saved.
    """
    Session.objects.filter(user_id=str(user.id)).delete()
    APIToken.objects.filter(user=user, is_active=True).update(is_active=False)

    # Revoke every app this account installed into a workspace, even one it didn't publish:
    # proving the mailbox only vouches for the installing identity, not for the app itself.
    installed = AppInstallation.objects.filter(installed_by=user)
    _deactivate_bots(User.objects.filter(pk__in=installed.values("bot_user_id"), is_bot=True))
    installed.delete()

    # Delete every app this account published: it holds that app's plaintext client secret,
    # so revoking tokens isn't enough. Deleting cascades to its own remaining installations,
    # access tokens, refresh tokens and grants.
    published = Application.objects.filter(user=user)
    _deactivate_bots(User.objects.filter(appinstallation__application__in=published, is_bot=True))
    published.delete()

    # Delete narrowest-lived credentials first (a grant expires in minutes and, once gone,
    # mints nothing further), then refresh tokens (stop minting new access tokens), then
    # access tokens last — narrows, even if it can't fully close, the window for an exchange
    # already in flight when this runs.
    get_grant_model().objects.filter(user=user).delete()
    get_refresh_token_model().objects.filter(user=user).delete()
    get_access_token_model().objects.filter(user=user).delete()
