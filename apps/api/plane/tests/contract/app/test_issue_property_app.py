# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, IssueType, Project, ProjectIssueType, ProjectMember, WorkspaceMember
from plane.ext.models import IssueProperty, IssuePropertyValue
from plane.tests.factories import UserFactory

ADMIN, MEMBER, GUEST = 20, 15, 5


def _properties_url(slug, project_id, type_id, property_id=None):
    base = f"/api/workspaces/{slug}/projects/{project_id}/issue-types/{type_id}/properties/"
    if property_id is None:
        return base
    return f"{base}{property_id}/"


def _values_url(slug, project_id, issue_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/issues/{issue_id}/property-values/"


def _project(workspace, name):
    return Project.objects.create(name=name, identifier=uuid4().hex[:8], workspace=workspace)


def _client_for(workspace, project, *, role):
    user = UserFactory()
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def _link_type(workspace, project, name="Story"):
    issue_type = IssueType.objects.create(workspace=workspace, name=name)
    ProjectIssueType.objects.create(project=project, issue_type=issue_type, workspace=workspace)
    return issue_type


@pytest.fixture
def project(db, workspace, create_user):
    created = _project(workspace, "Properties")
    ProjectMember.objects.create(project=created, member=create_user, role=ADMIN)
    return created


@pytest.mark.contract
@pytest.mark.django_db
class TestIssuePropertyContract:
    def test_admin_writes_and_member_or_guest_only_reads(self, session_client, workspace, project):
        issue_type = _link_type(workspace, project)
        url = _properties_url(workspace.slug, project.id, issue_type.id)

        created = session_client.post(url, {"name": "Severity", "property_type": "text"}, format="json")
        assert created.status_code == status.HTTP_201_CREATED, created.data
        property_id = created.data["id"]
        detail = _properties_url(workspace.slug, project.id, issue_type.id, property_id)

        for role in (MEMBER, GUEST):
            client, _user = _client_for(workspace, project, role=role)
            assert client.get(url).status_code == status.HTTP_200_OK
            assert client.get(detail).status_code == status.HTTP_200_OK
            denied = client.post(url, {"name": f"Extra {role}", "property_type": "text"}, format="json")
            assert denied.status_code == status.HTTP_403_FORBIDDEN, denied.data
            renamed = client.patch(detail, {"name": "Renamed"}, format="json")
            assert renamed.status_code == status.HTTP_403_FORBIDDEN, renamed.data
            removed = client.delete(detail)
            assert removed.status_code == status.HTTP_403_FORBIDDEN, removed.data

        assert IssueProperty.objects.filter(pk=property_id, name="Severity").exists()

        # Setting values on an issue follows the same rule as editing any other issue
        # field (plane.app.views.issue.base partial_update): admin and member, not guest.
        member_client, _member = _client_for(workspace, project, role=MEMBER)
        issue = Issue.objects.create(name="Item", project=project, workspace=workspace, type=issue_type)
        values_url = _values_url(workspace.slug, project.id, issue.id)
        assert member_client.get(values_url).status_code == status.HTTP_200_OK
        posted_values = member_client.post(values_url, {property_id: ["hello"]}, format="json")
        assert posted_values.status_code == status.HTTP_200_OK, posted_values.data
        assert IssuePropertyValue.objects.filter(issue=issue, property_id=property_id).exists()

        guest_client, _guest = _client_for(workspace, project, role=GUEST)
        denied_values = guest_client.post(values_url, {property_id: ["from guest"]}, format="json")
        assert denied_values.status_code == status.HTTP_403_FORBIDDEN, denied_values.data

    def test_project_admin_without_workspace_admin_cannot_mutate_shared_properties(
        self, session_client, workspace, project, create_user
    ):
        """A type can be linked to several projects; only a workspace admin may
        create, rename or delete its properties — not just an admin of one of
        the linked projects, since that would let them affect every other
        project sharing the type."""
        other = _project(workspace, "Other")
        issue_type = _link_type(workspace, project, name="Bug")
        ProjectIssueType.objects.create(project=other, issue_type=issue_type, workspace=workspace)

        other_user = UserFactory()
        WorkspaceMember.objects.create(workspace=workspace, member=other_user, role=MEMBER)
        ProjectMember.objects.create(project=other, member=other_user, role=ADMIN)
        other_admin_client = APIClient()
        other_admin_client.force_authenticate(user=other_user)

        url = _properties_url(workspace.slug, other.id, issue_type.id)
        created = session_client.post(url, {"name": "Severity", "property_type": "text"}, format="json")
        assert created.status_code == status.HTTP_201_CREATED, created.data
        property_id = created.data["id"]
        detail = _properties_url(workspace.slug, other.id, issue_type.id, property_id)

        denied_create = other_admin_client.post(url, {"name": "Leak", "property_type": "text"}, format="json")
        assert denied_create.status_code == status.HTTP_403_FORBIDDEN, denied_create.data
        denied_patch = other_admin_client.patch(detail, {"name": "Renamed"}, format="json")
        assert denied_patch.status_code == status.HTTP_403_FORBIDDEN, denied_patch.data
        denied_delete = other_admin_client.delete(detail)
        assert denied_delete.status_code == status.HTTP_403_FORBIDDEN, denied_delete.data
        assert IssueProperty.objects.filter(pk=property_id, name="Severity").exists()

    def test_property_type_is_immutable(self, session_client, workspace, project):
        issue_type = _link_type(workspace, project)
        created = session_client.post(
            _properties_url(workspace.slug, project.id, issue_type.id),
            {"name": "Effort", "property_type": "text"},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        detail = _properties_url(workspace.slug, project.id, issue_type.id, created.data["id"])

        changed = session_client.patch(detail, {"property_type": "number"}, format="json")
        assert changed.status_code == status.HTTP_400_BAD_REQUEST, changed.data
        assert "property_type" in changed.data
        prop = IssueProperty.objects.get(pk=created.data["id"])
        assert prop.property_type == "text"

        renamed = session_client.patch(detail, {"name": "Effort notes", "property_type": "text"}, format="json")
        assert renamed.status_code == status.HTTP_200_OK, renamed.data
        prop.refresh_from_db()
        assert prop.name == "Effort notes"
        assert prop.property_type == "text"

    def test_properties_are_scoped_to_the_project_type_link(self, session_client, workspace, project, create_user):
        other = _project(workspace, "Other")
        ProjectMember.objects.create(project=other, member=create_user, role=ADMIN)
        issue_type = _link_type(workspace, project, name="Bug")

        created = session_client.post(
            _properties_url(workspace.slug, project.id, issue_type.id),
            {"name": "Severity", "property_type": "text"},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        property_id = created.data["id"]

        other_collection = _properties_url(workspace.slug, other.id, issue_type.id)
        assert session_client.get(other_collection).status_code == status.HTTP_404_NOT_FOUND
        assert (
            session_client.post(
                other_collection, {"name": "Leak", "property_type": "text"}, format="json"
            ).status_code
            == status.HTTP_404_NOT_FOUND
        )
        other_detail = _properties_url(workspace.slug, other.id, issue_type.id, property_id)
        assert session_client.get(other_detail).status_code == status.HTTP_404_NOT_FOUND
        leak = session_client.patch(other_detail, {"name": "Leak"}, format="json")
        assert leak.status_code == status.HTTP_404_NOT_FOUND

        own_issue = Issue.objects.create(name="Own", project=project, workspace=workspace, type=issue_type)
        other_issue = Issue.objects.create(name="Other", project=other, workspace=workspace, type=issue_type)
        assert (
            session_client.get(_values_url(workspace.slug, other.id, own_issue.id)).status_code
            == status.HTTP_404_NOT_FOUND
        )
        rejected = session_client.post(
            _values_url(workspace.slug, other.id, other_issue.id),
            {property_id: ["secret"]},
            format="json",
        )
        assert rejected.status_code == status.HTTP_400_BAD_REQUEST, rejected.data
        assert not IssuePropertyValue.objects.filter(property_id=property_id).exists()

    def test_name_can_be_reused_after_soft_delete(self, session_client, workspace, project):
        issue_type = _link_type(workspace, project)
        url = _properties_url(workspace.slug, project.id, issue_type.id)
        body = {"name": "Priority", "property_type": "text"}

        first = session_client.post(url, body, format="json")
        assert first.status_code == status.HTTP_201_CREATED, first.data
        deleted = session_client.delete(_properties_url(workspace.slug, project.id, issue_type.id, first.data["id"]))
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert not IssueProperty.objects.filter(pk=first.data["id"]).exists()
        assert IssueProperty.all_objects.get(pk=first.data["id"]).deleted_at is not None

        second = session_client.post(url, body, format="json")
        assert second.status_code == status.HTTP_201_CREATED, second.data
        assert second.data["id"] != first.data["id"]

        third = session_client.post(url, body, format="json")
        assert third.status_code == status.HTTP_400_BAD_REQUEST, third.data
        assert "name" in third.data
        assert IssueProperty.objects.filter(issue_type=issue_type, name="Priority").count() == 1

    def test_options_are_rejected_on_non_select_properties(self, session_client, workspace, project):
        issue_type = _link_type(workspace, project)
        response = session_client.post(
            _properties_url(workspace.slug, project.id, issue_type.id),
            {"name": "Notes", "property_type": "text", "options": [{"name": "A"}]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "options" in response.data
        assert not IssueProperty.objects.filter(issue_type=issue_type).exists()

    def test_value_round_trip_for_every_property_type(self, session_client, workspace, project, create_user):
        issue_type = _link_type(workspace, project)
        url = _properties_url(workspace.slug, project.id, issue_type.id)
        _member_client, member = _client_for(workspace, project, role=MEMBER)

        def create(**body):
            response = session_client.post(url, body, format="json")
            assert response.status_code == status.HTTP_201_CREATED, response.data
            return response.data

        text = create(name="Summary", property_type="text")
        number = create(name="Points", property_type="number")
        date = create(name="Due", property_type="date")
        boolean = create(name="Flagged", property_type="boolean")
        select = create(
            name="Status",
            property_type="select",
            options=[{"name": "Open", "sort_order": 1}, {"name": "Closed", "sort_order": 2}],
        )
        multi = create(
            name="Tags",
            property_type="multi_select",
            options=[{"name": "Api", "sort_order": 1}, {"name": "Ui", "sort_order": 2}],
        )
        member_field = create(name="Reviewer", property_type="member")
        open_option = select["options"][0]["id"]
        api_option = multi["options"][0]["id"]
        ui_option = multi["options"][1]["id"]

        issue = Issue.objects.create(
            name="Item", project=project, workspace=workspace, type=issue_type, created_by=create_user
        )
        values_url = _values_url(workspace.slug, project.id, issue.id)
        payload = {
            text["id"]: ["hello"],
            number["id"]: [1.5],
            date["id"]: ["2026-04-01"],
            boolean["id"]: [False],
            select["id"]: [open_option],
            multi["id"]: [ui_option, api_option],
            member_field["id"]: [str(member.id)],
        }
        saved = session_client.post(values_url, payload, format="json")
        assert saved.status_code == status.HTTP_200_OK, saved.data
        fetched = session_client.get(values_url)
        assert fetched.status_code == status.HTTP_200_OK, fetched.data
        assert fetched.data[text["id"]] == ["hello"]
        assert fetched.data[number["id"]] == [1.5]
        assert fetched.data[date["id"]] == ["2026-04-01"]
        assert fetched.data[boolean["id"]] == [False]
        assert fetched.data[select["id"]] == [open_option]
        assert fetched.data[multi["id"]] == [api_option, ui_option]
        assert fetched.data[member_field["id"]] == [str(member.id)]

        replaced = session_client.post(values_url, {text["id"]: ["updated"]}, format="json")
        assert replaced.status_code == status.HTTP_200_OK, replaced.data
        assert replaced.data[text["id"]] == ["updated"]
        assert replaced.data[number["id"]] == [1.5]
        assert IssuePropertyValue.objects.filter(issue=issue, property_id=number["id"]).exists()

        duplicated = session_client.post(values_url, {multi["id"]: [api_option, api_option]}, format="json")
        assert duplicated.status_code == status.HTTP_400_BAD_REQUEST, duplicated.data
        assert IssuePropertyValue.objects.filter(issue=issue, property_id=multi["id"]).count() == 2

    def test_member_must_be_an_active_project_member(self, session_client, workspace, project, create_user):
        issue_type = _link_type(workspace, project)
        url = _properties_url(workspace.slug, project.id, issue_type.id)
        text = session_client.post(url, {"name": "Summary", "property_type": "text"}, format="json")
        member_field = session_client.post(url, {"name": "Reviewer", "property_type": "member"}, format="json")
        assert text.status_code == status.HTTP_201_CREATED, text.data
        assert member_field.status_code == status.HTTP_201_CREATED, member_field.data

        outsider = UserFactory()
        issue = Issue.objects.create(name="Item", project=project, workspace=workspace, type=issue_type)
        response = session_client.post(
            _values_url(workspace.slug, project.id, issue.id),
            {text.data["id"]: ["kept"], member_field.data["id"]: [str(outsider.id)]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "not an active member" in response.data["error"]
        assert not IssuePropertyValue.objects.filter(issue=issue).exists()
        assert create_user.id != outsider.id

    def test_option_must_belong_to_the_property(self, session_client, workspace, project):
        issue_type = _link_type(workspace, project)
        url = _properties_url(workspace.slug, project.id, issue_type.id)
        first = session_client.post(
            url,
            {"name": "Status", "property_type": "select", "options": [{"name": "Open"}]},
            format="json",
        )
        second = session_client.post(
            url,
            {"name": "Priority", "property_type": "select", "options": [{"name": "High"}]},
            format="json",
        )
        assert first.status_code == status.HTTP_201_CREATED, first.data
        assert second.status_code == status.HTTP_201_CREATED, second.data

        issue = Issue.objects.create(name="Item", project=project, workspace=workspace, type=issue_type)
        foreign_option = second.data["options"][0]["id"]
        response = session_client.post(
            _values_url(workspace.slug, project.id, issue.id),
            {first.data["id"]: [foreign_option]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "does not belong" in response.data["error"]
        assert not IssuePropertyValue.objects.filter(issue=issue).exists()

    def test_restricted_guest_cannot_read_another_users_issue_values(
        self, session_client, workspace, project, create_user
    ):
        issue_type = _link_type(workspace, project)
        created = session_client.post(
            _properties_url(workspace.slug, project.id, issue_type.id),
            {"name": "Summary", "property_type": "text"},
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        issue = Issue.objects.create(
            name="Private", project=project, workspace=workspace, type=issue_type, created_by=create_user
        )
        session_client.post(
            _values_url(workspace.slug, project.id, issue.id),
            {created.data["id"]: ["secret"]},
            format="json",
        )

        guest_client, _guest = _client_for(workspace, project, role=GUEST)
        response = guest_client.get(_values_url(workspace.slug, project.id, issue.id))
        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
        assert guest_client.get(_properties_url(workspace.slug, project.id, issue_type.id)).status_code == (
            status.HTTP_200_OK
        )
