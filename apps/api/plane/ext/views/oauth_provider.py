# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from urllib.parse import parse_qs, urlencode, urlsplit

from django.conf import settings
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest, HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.clickjacking import xframe_options_deny
from oauth2_provider.generators import generate_client_secret
from oauth2_provider.views import AuthorizationView
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView, BaseViewSet
from plane.db.models import User, Workspace, WorkspaceMember
from plane.ext import oauth_validator
from plane.ext.models import Application, AppInstallation


class GrantTypeField(serializers.ChoiceField):
    def to_internal_value(self, data):
        return oauth_validator.GRANT_TYPES[super().to_internal_value(data)]

    def to_representation(self, value):
        return value.replace("-", "_")


class ApplicationSerializer(serializers.ModelSerializer):
    grant_type = GrantTypeField(
        source="authorization_grant_type",
        choices=list(oauth_validator.GRANT_TYPES),
        default=Application.GRANT_CLIENT_CREDENTIALS,
    )
    redirect_uri = serializers.URLField(source="redirect_uris")
    scopes = serializers.ListField(
        child=serializers.ChoiceField(choices=list(settings.OAUTH2_PROVIDER["SCOPES"])), allow_empty=False
    )
    name = serializers.CharField(max_length=255)

    class Meta:
        model = Application
        fields = (
            "id",
            "name",
            "setup_url",
            "redirect_uri",
            "webhook_url",
            "enable_app_mentions",
            "scopes",
            "grant_type",
        )

    def validate_redirect_uri(self, value):
        uri = urlsplit(value)
        local = uri.hostname in {"localhost", "127.0.0.1", "::1"}
        if (uri.scheme != "https" and not (local and uri.scheme == "http")) or uri.username is not None or "#" in value:
            raise serializers.ValidationError("Use HTTPS or an HTTP loopback URL without credentials or fragments.")
        if {"state", "app_installation_id", "error"}.intersection(parse_qs(uri.query, keep_blank_values=True)):
            raise serializers.ValidationError("Reserved OAuth response parameter.")
        return value


class OAuthApplicationViewSet(BaseViewSet):
    model = Application
    serializer_class = ApplicationSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not oauth_validator.provider_enabled():
            raise Http404

    def get_queryset(self):
        return Application.objects.filter(workspace__slug=self.kwargs["slug"]).order_by("name")

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def list(self, request, slug):
        return Response(self.get_serializer(self.get_queryset(), many=True).data)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def retrieve(self, request, slug, pk):
        return Response(self.get_serializer(self.get_object()).data)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def create(self, request, slug):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        secret = generate_client_secret()
        app = serializer.save(
            workspace=get_object_or_404(Workspace, slug=slug),
            user=request.user,
            client_secret=secret,
            client_type=Application.CLIENT_CONFIDENTIAL,
        )
        return Response(
            {**serializer.data, "client_id": app.client_id, "client_secret": secret},
            status=201,
            headers={"Cache-Control": "no-store"},
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @transaction.atomic
    def destroy(self, request, slug, pk):
        app = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        bots = User.objects.filter(appinstallation__application=app, is_bot=True)
        WorkspaceMember.objects.filter(member__in=bots).update(is_active=False)
        bots.update(is_active=False)
        app.delete()
        return Response(status=204)


class AppInstallationDeleteView(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @transaction.atomic
    def delete(self, request, slug, app_installation_id):
        installation = get_object_or_404(
            AppInstallation.objects.select_for_update(of=("self",)),
            workspace__slug=slug,
            pk=app_installation_id,
        )
        WorkspaceMember.objects.filter(
            workspace_id=installation.workspace_id, member_id=installation.bot_user_id
        ).update(is_active=False)
        User.objects.filter(pk=installation.bot_user_id, is_bot=True).update(is_active=False)
        installation.delete()
        return Response(status=204)


@method_decorator([never_cache, csrf_protect, xframe_options_deny], name="dispatch")
class AuthorizeAppView(AuthorizationView):
    http_method_names = ["get", "post"]

    def handle_no_permission(self):
        return render(self.request, "oauth2_provider/authorize_user.html", {"login_url": settings.WEB_URL or "/"})

    def get(self, request):
        return self.consent(request, request.GET)

    def post(self, request):
        return self.consent(request, request.POST)

    def consent(self, request, data):
        if not oauth_validator.provider_enabled():
            raise Http404
        app = get_object_or_404(Application, client_id=data.get("client_id"), workspace__deleted_at__isnull=True)
        if data.get("redirect_uri") != app.redirect_uris:
            return HttpResponseBadRequest()
        if app.authorization_grant_type == Application.GRANT_AUTHORIZATION_CODE:
            if (
                request.user.is_bot
                or not WorkspaceMember.objects.filter(
                    workspace_id=app.workspace_id, member=request.user, is_active=True
                ).exists()
            ):
                return HttpResponseForbidden()
            self.template_name = "oauth2_provider/authorize_user.html"
            if request.method == "POST":
                return super().post(request)
            return super().get(request)
        memberships = WorkspaceMember.objects.select_related("workspace").filter(
            member=request.user, role=ROLE.ADMIN.value, is_active=True, workspace__deleted_at__isnull=True
        )
        if not memberships:
            return HttpResponseForbidden()
        state = data.get("state", "")
        if request.method == "GET":
            return render(request, self.template_name, {"app": app, "memberships": memberships, "state": state})
        params = {"state": state} if state else {}
        if data.get("allow") == "yes":
            membership = next((m for m in memberships if str(m.workspace_id) == data.get("workspace")), None)
            if not membership:
                return HttpResponseForbidden()
            installation = AppInstallation.install(app, membership.workspace, request.user)
            params["app_installation_id"] = installation.pk
        else:
            params["error"] = "access_denied"
        separator = "&" if "?" in app.redirect_uris else "?"
        return HttpResponseRedirect(app.redirect_uris + separator + urlencode(params))


def _bot_installation_detail(installation):
    workspace = installation.workspace
    return {
        "workspace": workspace.pk,
        "workspace_detail": {"id": workspace.pk, "name": workspace.name, "slug": workspace.slug},
        "app_bot": {"id": installation.bot_user_id, "display_name": installation.bot_user.display_name},
    }


def _bot_installation_payload(installation):
    # Flat shape for the list form: plane-mcp-server's PlaneOAuthAppInstallation
    # model requires app_bot/installed_by as plain id strings, not nested objects.
    workspace = installation.workspace
    return {
        "id": str(installation.pk),
        "workspace": str(workspace.pk),
        "workspace_detail": {"id": str(workspace.pk), "name": workspace.name, "slug": workspace.slug},
        "application": str(installation.application_id),
        "installed_by": str(installation.installed_by_id) if installation.installed_by_id else None,
        "app_bot": str(installation.bot_user_id),
        "created_at": installation.created_at.isoformat(),
        "updated_at": installation.updated_at.isoformat(),
        "status": "active",
    }


def _user_installation_payload(application, user):
    # A user token has no AppInstallation/bot: it acts as the authorizing human,
    # scoped to the single workspace that published the Application (see
    # UserTokenAuthentication's workspace cross-check). Clients such as
    # plane-mcp-server still expect this endpoint's shape to discover that scope.
    workspace = application.workspace
    return {
        "id": str(application.pk),
        "workspace": str(workspace.pk),
        "workspace_detail": {"id": str(workspace.pk), "name": workspace.name, "slug": workspace.slug},
        "application": str(application.pk),
        "installed_by": str(user.pk),
        "app_bot": str(user.pk),
        "created_at": application.created.isoformat(),
        "updated_at": application.updated.isoformat(),
        "status": "active",
    }


class AppInstallationDetailView(APIView):
    authentication_classes = [oauth_validator.BotAuthentication, oauth_validator.UserTokenAuthentication]
    permission_classes = [IsAuthenticated]
    # No `slug` in this route: safe to exempt from OAuth workspace confinement, every branch
    # below derives its response from the token's own installation/application, never from a
    # URL-supplied workspace.
    oauth_token_scope_exempt = True

    def get(self, request):
        installation_id = request.query_params.get("id")
        installation = getattr(request, "installation", None)
        if installation is not None:
            if installation_id:
                if installation_id != str(installation.pk):
                    raise Http404
                return Response(_bot_installation_detail(installation))
            return Response([_bot_installation_payload(installation)])
        if installation_id:
            raise Http404
        return Response([_user_installation_payload(request.auth.application, request.user)])
