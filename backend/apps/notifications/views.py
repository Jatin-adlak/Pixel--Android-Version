from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import AuthSession
from apps.community.models import Spotlight
from apps.community.queries import MemberView, page

from .events import REMINDER_LEAD
from .inbox import inbox_for, inbox_item, resolve
from .models import Device, EventReminder, InboxState, Kind, Preferences

INBOX_FILTERS = {
    "follow_requests": Q(kind=Kind.FOLLOW_REQUEST),
    "announcements": Q(
        kind__in=[Kind.ANNOUNCEMENT, Kind.POST, Kind.MOMENT, Kind.GALLERY, Kind.REMINDER]
    ),
}
INBOX_FILTERS["interactions"] = ~(INBOX_FILTERS["follow_requests"] | INBOX_FILTERS["announcements"])


class InboxView(MemberView):
    def get(self, request):
        items = inbox_for(request.user).filter(
            Q(recipient__isnull=False) | Q(viewer_read_at__isnull=True)
        )
        category = request.query_params.get("category")
        if category and category not in INBOX_FILTERS:
            raise ValidationError("Choose a valid inbox filter.")
        filtered = items.filter(INBOX_FILTERS[category]) if category else items
        response = page(request, filtered, inbox_item)
        response.data["unread_count"] = items.filter(viewer_read_at__isnull=True).count()
        return response


class ReadAllView(MemberView):
    @transaction.atomic
    def post(self, request):
        now = timezone.now()
        items = inbox_for(request.user).filter(viewer_read_at__isnull=True)
        items.filter(recipient=request.user).update(read_at=now)
        shared_ids = list(items.filter(recipient__isnull=True).values_list("pk", flat=True))
        InboxState.objects.bulk_create(
            [InboxState(user=request.user, notification_id=pk, read_at=now) for pk in shared_ids],
            update_conflicts=True,
            update_fields=["read_at"],
            unique_fields=["notification", "user"],
        )
        return Response(status=204)


class NotificationView(MemberView):
    def get(self, request, pk):
        item = get_object_or_404(inbox_for(request.user), pk=pk)
        return Response({**inbox_item(item), "destination": resolve(item)})

    def patch(self, request, pk):
        item = get_object_or_404(inbox_for(request.user), pk=pk)
        if item.viewer_read_at is None:
            now = timezone.now()
            if item.recipient_id is None:
                InboxState.objects.update_or_create(
                    notification=item, user=request.user, defaults={"read_at": now}
                )
            else:
                item.read_at = now
                item.save(update_fields=["read_at"])
            item.viewer_read_at = now
        return Response({**inbox_item(item), "destination": resolve(item)})

    def delete(self, request, pk):
        item = get_object_or_404(inbox_for(request.user), pk=pk)
        if item.kind == Kind.FOLLOW_REQUEST:
            raise ValidationError("Accept or decline this follow request to remove it.")
        now = timezone.now()
        if item.recipient_id is None:
            InboxState.objects.update_or_create(
                notification=item, user=request.user, defaults={"dismissed_at": now}
            )
        else:
            inbox_for(request.user).filter(pk=pk).update(dismissed_at=now, push_pending=False)
        return Response(status=204)


class PreferencesSerializer(serializers.ModelSerializer):
    class Meta:
        model = Preferences
        fields = ("campus", "social", "face_search", "reminders")


def require_not_owner(user):
    if user.email == settings.MAIN_ADMIN_EMAIL:
        raise PermissionDenied("The PIXEL owner manages updates through Admin Studio.")


class PreferencesView(MemberView):
    def get(self, request):
        if request.user.email == settings.MAIN_ADMIN_EMAIL:
            return Response(dict.fromkeys(PreferencesSerializer.Meta.fields, False))
        value = Preferences.objects.filter(user=request.user).first() or Preferences(
            user=request.user
        )
        return Response(PreferencesSerializer(value).data)

    def patch(self, request):
        require_not_owner(request.user)
        with transaction.atomic():
            value, _ = Preferences.objects.select_for_update().get_or_create(user=request.user)
            serializer = PreferencesSerializer(value, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data)


class DeviceSerializer(serializers.Serializer):
    token = serializers.RegexField(
        r"^(ExpoPushToken|ExponentPushToken)\[[a-zA-Z0-9_-]{8,150}\]\Z", max_length=180
    )


class DeviceView(MemberView):
    @transaction.atomic
    def put(self, request, installation_id):
        require_not_owner(request.user)
        serializer = DeviceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = get_object_or_404(
            AuthSession.objects.select_for_update(),
            pk=request.auth.get("sid"),
            user=request.user,
            revoked=False,
            expires_at__gt=timezone.now(),
        )
        token = serializer.validated_data["token"]
        # Re-registering an installation replaces the prior device row and its queued pushes.
        existing = Device.objects.filter(
            installation_id=installation_id, session=session, token=token, enabled=True
        )
        if not existing.exists():
            Device.objects.filter(token=token).delete()
            Device.objects.filter(installation_id=installation_id).delete()
            Device.objects.create(installation_id=installation_id, token=token, session=session)
        return Response(status=204)

    def delete(self, request, installation_id):
        Device.objects.filter(
            installation_id=installation_id,
            session__user=request.user,
            session_id=request.auth.get("sid"),
        ).delete()
        return Response(status=204)


class ReminderView(MemberView):
    def get(self, request, pk):
        event = get_object_or_404(Spotlight, pk=pk, published=True)
        enabled = EventReminder.objects.filter(event=event, user=request.user).exists()
        eligible = request.user.email != settings.MAIN_ADMIN_EMAIL and (
            enabled or event.starts_at > timezone.now() + REMINDER_LEAD
        )
        return Response({"enabled": enabled, "eligible": eligible})

    def put(self, request, pk):
        require_not_owner(request.user)
        event = get_object_or_404(Spotlight, pk=pk, published=True, starts_at__gt=timezone.now())
        if event.starts_at <= timezone.now() + REMINDER_LEAD:
            raise ValidationError(
                "This event starts in less than 24 hours, so the reminder window has passed."
            )
        EventReminder.objects.get_or_create(event=event, user=request.user)
        return Response({"enabled": True})

    def delete(self, request, pk):
        EventReminder.objects.filter(event_id=pk, user=request.user).delete()
        return Response(status=204)
