# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from base64 import urlsafe_b64encode
from hashlib import sha256
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import pytest
from django.contrib.auth.hashers import check_password
from django.test import Client, RequestFactory

from plane.ext.oauth_validator import BotAuthentication, UserTokenAuthentication

from plane.db.models import ProjectMember, WorkspaceMember
from plane.ext.models import AppInstallation, Application
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory, WorkspaceFactory

pytestmark = [pytest.mark.contract, pytest.mark.django_db]

AUTHORIZE = "/auth/o/authorize-app/"
TOKEN = "/auth/o/token/"
DETAIL = "/auth/o/app-installation/"
ME = "/api/v1/users/me/"
REGISTRATION = {
    "name": "Calendar",
    "setup_url": "https://calendar.example.com/setup",
    "redirect_uri": "https://calendar.example.com/callback",
    "webhook_url": "https://calendar.example.com/webhook",
    "enable_app_mentions": False,
    "scopes": ["workspaces:read", "projects:read"],
}


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    monkeypatch.setattr("plane.ext.oauth_validator.provider_enabled", lambda: True)


@pytest.fixture
def applications(workspace):
    return f"/api/workspaces/{workspace.slug}/applications/"


@pytest.fixture
def registration(session_client, applications):
    response = session_client.post(applications, REGISTRATION, format="json")
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def consent(registration, workspace):
    return {
        "client_id": registration["client_id"],
        "redirect_uri": REGISTRATION["redirect_uri"],
        "workspace": str(workspace.pk),
        "state": "opaque +/=?&",
        "allow": "yes",
    }


def install(browser, consent):
    response = browser.post(AUTHORIZE, consent)
    assert response.status_code == 302
    redirect = urlsplit(response.url)
    assert redirect._replace(query="").geturl() == REGISTRATION["redirect_uri"]
    params = parse_qs(redirect.query)
    assert params["state"] == [consent["state"]]
    return params["app_installation_id"][0]


def exchange(registration, **fields):
    body = {
        "client_id": registration["client_id"],
        "client_secret": registration["client_secret"],
        "grant_type": "client_credentials",
        **fields,
    }
    return Client().post(TOKEN, urlencode(body), content_type="application/x-www-form-urlencoded")


def test_registration_credentials_are_one_time(session_client, applications, registration, create_user):
    app = Application.objects.get(client_id=registration["client_id"])
    assert check_password(registration["client_secret"], app.client_secret)
    detail = f"{applications}{app.pk}/"
    listed = session_client.get(applications).json()
    assert listed == [session_client.get(detail).json()]
    assert listed[0]["name"] == REGISTRATION["name"]
    assert {"client_secret", "client_id"}.isdisjoint(listed[0])
    other = WorkspaceFactory(owner=create_user)
    WorkspaceMember.objects.create(workspace=other, member=create_user, role=20)
    other_detail = f"/api/workspaces/{other.slug}/applications/{app.pk}/"
    assert session_client.get(other_detail).status_code == 404
    assert session_client.delete(other_detail).status_code == 404
    assert Application.objects.filter(pk=app.pk).exists()


def test_admin_consent_bot_identity_and_revocation(
    client, create_user, workspace, session_client, applications, registration, consent
):
    project = ProjectFactory(name="Installer's project", identifier="INS", workspace=workspace)
    ProjectMemberFactory(project=project, member=create_user)
    other_project = ProjectFactory(
        name="Project the installer can't see", identifier="OUT", workspace=workspace
    )
    client.force_login(create_user)
    page = client.get(AUTHORIZE, {"client_id": consent["client_id"], "redirect_uri": consent["redirect_uri"]})
    assert page.status_code == 200
    assert b"Member-level access" in page.content
    assert b"not yet enforced per API endpoint" in page.content
    for label in (REGISTRATION["name"], workspace.name, *REGISTRATION["scopes"]):
        assert label.encode() in page.content

    installation_id = install(client, consent)
    assert install(client, consent) == installation_id
    installation = AppInstallation.objects.get(app_installation_id=installation_id)
    bot = installation.bot_user
    assert bot.is_bot and bot.is_active and not bot.has_usable_password()
    assert installation.installed_by == create_user
    assert WorkspaceMember.objects.filter(workspace=workspace, member=bot, is_active=True, role=15).exists()
    # Granted only where the installing admin already has project access themselves...
    assert ProjectMember.objects.filter(project=project, member=bot, is_active=True, role=15).exists()
    # ...never in a project of the same workspace they aren't a member of (e.g. a Secret one).
    assert not ProjectMember.objects.filter(project=other_project, member=bot).exists()

    response = exchange(registration, app_installation_id=installation_id)
    assert response.status_code == 200
    result = response.json()
    assert "refresh_token" not in result
    assert result["expires_in"] == 86400
    assert set(result["scope"].split()) == set(REGISTRATION["scopes"])
    api = Client(HTTP_AUTHORIZATION=f"Bearer {result['access_token']}")
    assert api.get(ME).json()["id"] == str(bot.pk)
    issues_url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/issues/"
    assert api.get(issues_url).status_code == 200
    request = RequestFactory().get(ME, HTTP_AUTHORIZATION=f"Bearer {result['access_token']}")
    assert UserTokenAuthentication().authenticate(request) is None
    data = api.get(DETAIL, {"id": installation_id}).json()
    assert data["workspace"] == str(workspace.pk)
    assert data["workspace_detail"]["slug"] == workspace.slug
    assert data["app_bot"]["id"] == str(bot.pk)
    assert api.get(DETAIL, {"id": uuid4()}).status_code == 404
    listed = api.get(DETAIL).json()
    assert len(listed) == 1
    assert listed[0]["id"] == str(installation_id)
    assert listed[0]["app_bot"] == str(bot.pk)
    assert session_client.delete(f"{applications}{registration['id']}/").status_code == 204
    assert api.get(ME).status_code in (401, 403)


def test_nonadmin_cannot_register_or_install(client, workspace, applications, consent):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    client.force_login(user)
    assert client.post(applications, REGISTRATION, content_type="application/json").status_code == 403
    assert client.post(AUTHORIZE, consent).status_code == 403
    assert not AppInstallation.objects.exists()


def test_consent_requires_exact_redirect_and_csrf(create_user, consent):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(create_user)
    response = browser.post(AUTHORIZE, consent)
    # Plane renders its CSRF failure page with HTTP 200.
    assert "csrf_failure.html" in [template.name for template in response.templates]
    assert not AppInstallation.objects.exists()
    browser = Client()
    browser.force_login(create_user)
    assert browser.post(AUTHORIZE, {**consent, "redirect_uri": consent["redirect_uri"] + "?x=1"}).status_code == 400
    assert not AppInstallation.objects.exists()


def test_exchange_bound_to_installation_and_granted_scopes(
    client, create_user, consent, registration, session_client, applications
):
    client.force_login(create_user)
    installation_id = install(client, consent)
    other = session_client.post(applications, {**REGISTRATION, "name": "Other"}, format="json").json()
    assert exchange(other, app_installation_id=installation_id).status_code == 400
    assert exchange(registration).status_code == 400
    assert exchange(registration, app_installation_id="bad").status_code == 400
    assert exchange(registration, app_installation_id=installation_id, scope="projects:write").status_code == 400
    limited = exchange(registration, app_installation_id=installation_id, scope="projects:read")
    assert limited.status_code == 200
    assert limited.json()["scope"] == "projects:read"


def test_provider_switch_blocks_existing_tokens_and_new_exchanges(
    client, create_user, registration, consent, monkeypatch
):
    client.force_login(create_user)
    installation_id = install(client, consent)
    token = exchange(registration, app_installation_id=installation_id).json()["access_token"]
    api = Client(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api.get(ME).status_code == 200

    monkeypatch.setattr("plane.ext.oauth_validator.provider_enabled", lambda: False)
    assert api.get(ME).status_code in (401, 403)
    assert exchange(registration, app_installation_id=installation_id).status_code in (400, 401, 403, 404)


def test_uninstall_only_revokes_installing_workspace(client, create_user, workspace, registration, consent):
    # B publishes the app. A installs it under a different administrator.
    client.force_login(create_user)
    installation_b = install(client, consent)
    admin_a = UserFactory()
    workspace_a = WorkspaceFactory(owner=admin_a)
    WorkspaceMember.objects.create(workspace=workspace_a, member=admin_a, role=20)
    WorkspaceMember.objects.create(workspace=workspace_a, member=create_user, role=15)
    installer = Client()
    installer.force_login(admin_a)
    installation_a = install(installer, {**consent, "workspace": str(workspace_a.pk)})
    bot_a = AppInstallation.objects.get(pk=installation_a).bot_user

    def authenticated_api(installation_id):
        token = exchange(registration, app_installation_id=installation_id).json()["access_token"]
        return Client(HTTP_AUTHORIZATION=f"Bearer {token}")

    api_a = authenticated_api(installation_a)
    api_b = authenticated_api(installation_b)
    assert api_a.get(ME).status_code == 200
    assert api_b.get(ME).status_code == 200

    base = f"/api/workspaces/{workspace_a.slug}/app-installations/"
    assert client.delete(f"{base}{installation_a}/").status_code == 403
    assert installer.delete(f"{base}{installation_b}/").status_code == 404
    assert installer.delete(f"{base}{installation_a}/").status_code == 204
    assert not AppInstallation.objects.filter(pk=installation_a).exists()
    bot_a.refresh_from_db()
    assert not bot_a.is_active
    assert not WorkspaceMember.objects.get(workspace=workspace_a, member=bot_a).is_active
    assert api_a.get(ME).status_code in (401, 403)
    assert exchange(registration, app_installation_id=installation_a).status_code == 400

    assert Application.objects.filter(pk=registration["id"]).exists()
    assert api_b.get(DETAIL, {"id": installation_b}).json()["workspace"] == str(workspace.pk)
    assert authenticated_api(installation_b).get(ME).status_code == 200


def test_user_oauth_pkce_and_refresh(session_client, applications, workspace, registration, client):
    body = {**REGISTRATION, "grant_type": "authorization_code"}
    response = session_client.post(applications, body, format="json")
    assert response.status_code == 201
    app = response.json()
    assert app["grant_type"] == "authorization_code"
    assert registration["grant_type"] == "client_credentials"
    member = UserFactory()
    verifier = token_urlsafe(64)
    params = {
        "client_id": app["client_id"],
        "redirect_uri": body["redirect_uri"],
        "response_type": "code",
        "state": token_urlsafe(),
        "code_challenge": urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("="),
        "code_challenge_method": "S256",
    }
    anonymous = client.get(AUTHORIZE, params)
    assert b"Sign in to Plane" in anonymous.content
    assert client.get(AUTHORIZE, {**params, "client_id": "unknown"}).content == anonymous.content
    client.force_login(member)
    assert client.get(AUTHORIZE, params).status_code == 403
    WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
    page = client.get(AUTHORIZE, params)
    assert page.status_code == 200
    assert b'name="workspace"' not in page.content
    form = page.context["form"]
    fields = {field.name: field.value() or "" for field in form.hidden_fields()}
    approved = client.post(AUTHORIZE, {**fields, "allow": "yes"})
    assert approved.status_code == 302
    query = parse_qs(urlsplit(approved.url).query)
    assert query["state"] == [params["state"]]
    assert not AppInstallation.objects.exists()
    args = dict(grant_type="authorization_code", code=query["code"][0], redirect_uri=body["redirect_uri"])
    assert exchange(app, **args, code_verifier=token_urlsafe(64)).status_code == 400
    tokens = exchange(app, **args, code_verifier=verifier).json()
    access = tokens["access_token"]
    api = Client(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert api.get(ME).json()["id"] == str(member.pk)
    assert BotAuthentication().authenticate(RequestFactory().get(ME, HTTP_AUTHORIZATION=f"Bearer {access}")) is None
    assert api.get(DETAIL, {"id": uuid4()}).status_code == 404
    installations = api.get(DETAIL).json()
    assert len(installations) == 1
    assert installations[0]["workspace_detail"]["slug"] == workspace.slug
    assert installations[0]["app_bot"] == str(member.pk)
    assert exchange(app, app_installation_id=uuid4()).status_code in (400, 401)
    refresh = dict(grant_type="refresh_token", refresh_token=tokens["refresh_token"])
    assert exchange(registration, **refresh).status_code in (400, 401)
    assert exchange(app, **refresh, app_installation_id=uuid4()).status_code in (400, 401)
    renewed = exchange(app, **refresh).json()
    assert renewed["access_token"] != access
    assert renewed["refresh_token"] != tokens["refresh_token"]
    live_api = Client(HTTP_AUTHORIZATION=f"Bearer {renewed['access_token']}")
    assert live_api.get(ME).json()["id"] == str(member.pk)

    projects = f"/api/v1/workspaces/{workspace.slug}/projects/"
    assert live_api.get(projects).status_code == 200
    other_workspace = WorkspaceFactory(owner=member)
    WorkspaceMember.objects.create(workspace=other_workspace, member=member, role=20)
    assert live_api.get(f"/api/v1/workspaces/{other_workspace.slug}/projects/").status_code in (401, 403)


def test_generic_read_write_scopes_for_oauth_proxy_clients(session_client, applications):
    # plane-mcp-server (and other generic OAuth-proxy MCP clients) always request the
    # literal scopes "read"/"write" from the upstream provider, not our granular
    # Plane-specific scope names.
    body = {**REGISTRATION, "grant_type": "authorization_code", "scopes": ["read", "write"]}
    response = session_client.post(applications, body, format="json")
    assert response.status_code == 201
    assert response.json()["scopes"] == ["read", "write"]
