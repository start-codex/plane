# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
A member cannot pull another user's page under their own page and archive it:
only the owner or a project admin may change a page's parent.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, ProjectPage, User, WorkspaceMember


def _page_url(slug, project_id, page_id, suffix=""):
    return f"/api/workspaces/{slug}/projects/{project_id}/pages/{page_id}/{suffix}"


def _pages_url(slug, project_id):
    return f"/api/workspaces/{slug}/projects/{project_id}/pages/"


def _user(workspace, project, role):
    unique_id = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{unique_id}@plane.so", username=f"u_{unique_id}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return user


def _page(workspace, project, owner, access=Page.PUBLIC_ACCESS):
    page = Page.objects.create(workspace=workspace, owned_by=owner, access=access, name="Page")
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Pages Project", identifier="PP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.mark.contract
@pytest.mark.django_db
class TestPageParentArchiveScope:
    def test_member_cannot_reparent_foreign_page_to_archive_it(self, workspace, project):
        attacker = _user(workspace, project, 15)
        victim = _user(workspace, project, 15)
        third = _user(workspace, project, 15)
        own = _page(workspace, project, attacker)
        target = _page(workspace, project, victim)
        child = _page(workspace, project, third, access=Page.PRIVATE_ACCESS)
        Page.objects.filter(pk=child.pk).update(parent=target)

        client = APIClient()
        client.force_authenticate(user=attacker)
        response = client.patch(
            _page_url(workspace.slug, project.id, target.id), {"parent": str(own.id)}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

        client.post(_page_url(workspace.slug, project.id, own.id, "archive/"))
        target.refresh_from_db()
        child.refresh_from_db()
        assert target.parent_id is None
        assert target.archived_at is None
        assert child.archived_at is None

    def test_owner_can_still_set_parent(self, workspace, project):
        owner = _user(workspace, project, 15)
        parent = _page(workspace, project, owner)
        page = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.patch(
            _page_url(workspace.slug, project.id, page.id), {"parent": str(parent.id)}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        page.refresh_from_db()
        assert page.parent_id == parent.id

    def test_owner_can_update_sort_order(self, workspace, project):
        owner = _user(workspace, project, 15)
        page = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.patch(
            _page_url(workspace.slug, project.id, page.id), {"sort_order": 123.5}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["sort_order"] == 123.5
        page.refresh_from_db()
        assert page.sort_order == 123.5

    def test_child_page_is_in_list_and_retrievable_after_reparenting(self, workspace, project):
        owner = _user(workspace, project, 15)
        parent = _page(workspace, project, owner)
        child = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.patch(
            _page_url(workspace.slug, project.id, child.id), {"parent": str(parent.id)}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data

        list_response = client.get(_pages_url(workspace.slug, project.id))
        assert list_response.status_code == status.HTTP_200_OK, list_response.data
        assert child.id in {page["id"] for page in list_response.data}

        retrieve_response = client.get(_page_url(workspace.slug, project.id, child.id))
        assert retrieve_response.status_code == status.HTTP_200_OK, retrieve_response.data
        assert retrieve_response.data["id"] == child.id
        assert retrieve_response.data["parent"] == parent.id

    def test_project_admin_can_set_parent(self, workspace, project):
        owner = _user(workspace, project, 15)
        admin = _user(workspace, project, 20)
        parent = _page(workspace, project, admin)
        page = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=admin)
        response = client.patch(
            _page_url(workspace.slug, project.id, page.id), {"parent": str(parent.id)}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        page.refresh_from_db()
        assert page.parent_id == parent.id

    def test_member_can_still_edit_foreign_public_page(self, workspace, project):
        member = _user(workspace, project, 15)
        page = _page(workspace, project, _user(workspace, project, 15))

        client = APIClient()
        client.force_authenticate(user=member)
        response = client.patch(_page_url(workspace.slug, project.id, page.id), {"name": "New"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data

    def test_page_cannot_be_set_as_its_own_parent(self, workspace, project):
        owner = _user(workspace, project, 15)
        page = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.patch(_page_url(workspace.slug, project.id, page.id), {"parent": str(page.id)}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        page.refresh_from_db()
        assert page.parent_id is None

    def test_reparenting_cannot_create_a_cycle(self, workspace, project):
        owner = _user(workspace, project, 15)
        page_a = _page(workspace, project, owner)
        page_b = _page(workspace, project, owner)
        Page.objects.filter(pk=page_b.pk).update(parent=page_a)

        client = APIClient()
        client.force_authenticate(user=owner)
        # a is not b's parent yet, but setting a's parent to b would make a
        # its own grandparent (a -> b -> a)
        response = client.patch(
            _page_url(workspace.slug, project.id, page_a.id), {"parent": str(page_b.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        page_a.refresh_from_db()
        assert page_a.parent_id is None

    def test_sort_order_rejects_non_finite_values(self, workspace, project):
        owner = _user(workspace, project, 15)
        page = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        # DRF's own JSON renderer refuses to encode NaN/Infinity (format="json"
        # would raise client-side), but Python's json.loads accepts these
        # literals on decode, so an attacker sending a raw body still reaches
        # the server's parser; send the raw bytes to exercise that path.
        for bad_literal in ("NaN", "Infinity", "-Infinity"):
            response = client.patch(
                _page_url(workspace.slug, project.id, page.id),
                data=f'{{"sort_order": {bad_literal}}}',
                content_type="application/json",
            )
            assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        page.refresh_from_db()
        assert page.sort_order == Page.DEFAULT_SORT_ORDER

    def test_self_parent_cycle_check_is_not_bypassed_by_id_casing(self, workspace, project):
        """The cycle check must compare real pks, not raw request strings: a
        same-id value spelled with different case/hyphens must still match."""
        owner = _user(workspace, project, 15)
        page = _page(workspace, project, owner)
        differently_formatted_self_id = str(page.id).replace("-", "").upper()

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.patch(
            _page_url(workspace.slug, project.id, page.id),
            {"parent": differently_formatted_self_id},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        page.refresh_from_db()
        assert page.parent_id is None

    def test_reparenting_cannot_create_a_cycle_through_another_project(self, workspace, project):
        """A page's ancestor chain can leave the current project (a page can
        belong to several projects); the cycle check must keep following it
        instead of stopping at the project boundary and reporting no cycle."""
        owner = _user(workspace, project, 15)
        other = Project.objects.create(name="Other", identifier=uuid4().hex[:8].upper(), workspace=workspace)
        ProjectMember.objects.create(project=other, member=owner, workspace=workspace, role=15)

        page_x = _page(workspace, project, owner)
        page_y = _page(workspace, project, owner)
        page_z = _page(workspace, other, owner)  # linked only to "other", not "project"
        Page.objects.filter(pk=page_y.pk).update(parent=page_z)
        Page.objects.filter(pk=page_z.pk).update(parent=page_x)

        client = APIClient()
        client.force_authenticate(user=owner)
        # x -> y would close the loop x -> y -> z -> x, with z only visible
        # through "other", not through "project" (the project in the URL).
        response = client.patch(
            _page_url(workspace.slug, project.id, page_x.id), {"parent": str(page_y.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        page_x.refresh_from_db()
        assert page_x.parent_id is None

    def test_create_rejects_parent_from_another_project(self, workspace, project):
        owner = _user(workspace, project, 15)
        other = Project.objects.create(name="Other2", identifier=uuid4().hex[:8].upper(), workspace=workspace)
        ProjectMember.objects.create(project=other, member=owner, workspace=workspace, role=15)
        foreign_page = _page(workspace, other, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.post(
            _pages_url(workspace.slug, project.id),
            {"name": "New", "parent": str(foreign_page.id)},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert not Page.objects.filter(name="New", parent_id=foreign_page.id).exists()
