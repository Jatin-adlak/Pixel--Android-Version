"""Durable Android push outbox using fixed Expo endpoints."""

import logging
import uuid
from datetime import timedelta

import httpx
from django.conf import settings
from django.db import transaction
from django.db.models import Q

from .inbox import resolve
from .models import Device, InboxState, Kind, Notification, Preferences, PushDelivery

logger = logging.getLogger(__name__)
BATCH = 100
MAX_ATTEMPTS = 5
MAX_PUSH_AGE = timedelta(days=1)
SEND_URL = "https://exp.host/--/api/v2/push/send"
RECEIPTS_URL = "https://exp.host/--/api/v2/push/getReceipts"
SOCIAL = {Kind.FOLLOW_REQUEST, Kind.FOLLOW_ACCEPTED, Kind.COMMENT_LIKE, Kind.COMMENT_REPLY}
FACE_SEARCH = {Kind.FACE_MATCHES, Kind.FACE_NO_MATCHES, Kind.FACE_FAILED, Kind.FACE_TIMEOUT}


def wants_push(item, recipient):
    if (item.recipient_id and item.recipient_id != recipient.pk) or item.actor_id == recipient.pk:
        return False
    if recipient.email == settings.MAIN_ADMIN_EMAIL or not (
        recipient.is_active and recipient.email_verified and recipient.profile_completed
    ):
        return False
    prefs = getattr(recipient, "preferences", None) or Preferences(user=recipient)
    if item.kind in SOCIAL:
        return prefs.social
    if item.kind in FACE_SEARCH:
        return prefs.face_search
    return prefs.reminders if item.kind == Kind.REMINDER else prefs.campus


@transaction.atomic
def prepare_deliveries(now):
    items = list(
        Notification.objects.filter(push_pending=True, push_after__lte=now)
        .select_for_update(of=("self",), skip_locked=True)
        .order_by("push_after", "pk")[:BATCH]
    )
    devices = {}
    registered = Device.objects.filter(
        enabled=True,
        session__revoked=False,
        session__expires_at__gt=now,
    ).select_related("session__user__preferences")
    if not any(item.recipient_id is None for item in items):
        registered = registered.filter(session__user_id__in=[item.recipient_id for item in items])
    broadcast_devices = []
    for device in registered:
        devices.setdefault(device.session.user_id, []).append(device)
        broadcast_devices.append(device)
    PushDelivery.objects.bulk_create(
        [
            PushDelivery(notification=item, device=device)
            for item in items
            if item.dismissed_at is None
            and (item.expires_at is None or item.expires_at > now)
            and item.created_at > now - MAX_PUSH_AGE
            for device in (
                broadcast_devices
                if item.recipient_id is None
                else devices.get(item.recipient_id, ())
            )
            if device.updated_at <= item.created_at and wants_push(item, device.session.user)
        ],
        ignore_conflicts=True,
        batch_size=BATCH,
    )
    Notification.objects.filter(pk__in=[item.pk for item in items]).update(push_pending=False)
    return len(items)


@transaction.atomic
def claim(now, states):
    deliveries = list(
        PushDelivery.objects.filter(state__in=states, next_at__lte=now)
        .select_related("notification", "device__session__user__preferences")
        .select_for_update(of=("self",), skip_locked=True)
        .order_by("next_at", "pk")[:BATCH]
    )
    lease = uuid.uuid4()
    for delivery in deliveries:
        delivery.lease = lease
        delivery.next_at = now + timedelta(minutes=2)
        if "pending" in states:
            delivery.state = "sending"
            delivery.attempts += 1
    PushDelivery.objects.bulk_update(deliveries, ["state", "lease", "next_at", "attempts"])
    return deliveries


def save_state(delivery, state, **changes):
    return PushDelivery.objects.filter(pk=delivery.pk, lease=delivery.lease).update(
        state=state, lease=None, **changes
    )


def delivery_destination(delivery, now):
    device, item = delivery.device, delivery.notification
    session = device.session
    if (
        not device.enabled
        or session.revoked
        or session.expires_at <= now
        or item.dismissed_at
        or item.read_at
        or item.created_at <= now - MAX_PUSH_AGE
        or (item.expires_at and item.expires_at <= now)
        or not wants_push(item, session.user)
    ):
        return None
    if (
        item.recipient_id is None
        and InboxState.objects.filter(
            Q(dismissed_at__isnull=False) | Q(read_at__isnull=False),
            notification=item,
            user_id=session.user_id,
        ).exists()
    ):
        return None
    destination = resolve(item, now)
    return destination if destination["status"] == "available" else None


def expo(url, payload):
    headers = {"Accept": "application/json"}
    if settings.EXPO_PUSH_ACCESS_TOKEN:
        headers["Authorization"] = f"Bearer {settings.EXPO_PUSH_ACCESS_TOKEN}"
    response = httpx.post(url, json=payload, headers=headers, timeout=18)
    response.raise_for_status()
    return response.json()["data"]


def retry(delivery, now):
    if delivery.attempts >= MAX_ATTEMPTS:
        save_state(delivery, "failed")
        return
    save_state(
        delivery, "pending", next_at=now + timedelta(seconds=30 * 2 ** (delivery.attempts - 1))
    )


def process_error(delivery, provider_data, now):
    error = (provider_data.get("details") or {}).get("error")
    if error == "DeviceNotRegistered":
        if save_state(delivery, "failed"):
            Device.objects.filter(pk=delivery.device_id, token=delivery.device.token).update(
                enabled=False
            )
    elif error == "MessageRateExceeded":
        retry(delivery, now)
    else:
        if error in {"InvalidCredentials", "MismatchSenderId"}:
            logger.warning(
                "Android push credentials were rejected by Expo or Firebase (%s).", error
            )
        save_state(delivery, "failed")


def send_batch(now):
    sending = []
    for delivery in claim(now, {"pending", "sending"}):
        destination = delivery_destination(delivery, now)
        if delivery.attempts > MAX_ATTEMPTS or destination is None:
            save_state(delivery, "skipped")
        else:
            sending.append((delivery, destination))
    if not sending:
        return 0

    def message(delivery, destination):
        item = delivery.notification
        ttl = 600 if item.kind == Kind.FACE_MATCHES else 3600
        for deadline in (item.expires_at, destination.get("expires_at")):
            if deadline:
                ttl = max(0, min(ttl, int((deadline - now).total_seconds())))
        return {
            "to": delivery.device.token,
            # Personal details are only shown after the app verifies the signed-in account.
            "title": "New PIXEL update" if item.recipient_id else item.title,
            "body": "Open PIXEL to view your update." if item.recipient_id else item.body,
            "data": {"notification_id": str(item.pk)},
            "ttl": ttl,
            "channelId": "pixel-updates",
            "sound": "default",
            "priority": "high",
        }

    try:
        tickets = expo(
            SEND_URL, [message(delivery, destination) for delivery, destination in sending]
        )
        if not isinstance(tickets, list) or len(tickets) != len(sending):
            raise ValueError("Invalid Expo response size")
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        transient = not isinstance(exc, httpx.HTTPStatusError) or (
            exc.response.status_code == 429 or exc.response.status_code >= 500
        )
        for delivery, _ in sending:
            if transient:
                retry(delivery, now)
            else:
                save_state(delivery, "failed")
        return len(sending)
    for (delivery, _), ticket in zip(sending, tickets, strict=True):
        if ticket.get("status") == "ok" and ticket.get("id"):
            save_state(
                delivery, "receipt", ticket=ticket["id"], next_at=now + timedelta(minutes=15)
            )
        else:
            process_error(delivery, ticket, now)
    return len(sending)


def check_receipts(now):
    deliveries = claim(now, {"receipt"})
    if not deliveries:
        return 0
    try:
        receipts = expo(RECEIPTS_URL, {"ids": [delivery.ticket for delivery in deliveries]})
        if not isinstance(receipts, dict):
            raise ValueError("Invalid Expo receipt response")
    except (httpx.HTTPError, KeyError, ValueError):
        receipts = {}
    for delivery in deliveries:
        item = receipts.get(delivery.ticket)
        if not item:
            # Expo retains receipts for a limited time. Avoid querying ancient tickets.
            if now - delivery.notification.created_at > timedelta(hours=24):
                save_state(delivery, "failed")
            else:
                save_state(delivery, "receipt", next_at=now + timedelta(minutes=15))
        elif item.get("status") == "ok":
            save_state(delivery, "accepted")
        else:
            process_error(delivery, item, now)
    return len(deliveries)
