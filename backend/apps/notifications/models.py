import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Kind(models.TextChoices):
    ANNOUNCEMENT = "announcement", "Spotlight announcement"
    POST = "post", "New post"
    MOMENT = "moment", "New Moment"
    GALLERY = "gallery", "New gallery"
    FOLLOW_REQUEST = "follow_request", "Follow request"
    FOLLOW_ACCEPTED = "follow_accepted", "Follow request accepted"
    COMMENT_LIKE = "comment_like", "Comment liked"
    COMMENT_REPLY = "comment_reply", "Comment reply"
    FACE_MATCHES = "face_matches", "Photo search ready"
    FACE_NO_MATCHES = "face_no_matches", "Photo search complete"
    FACE_FAILED = "face_failed", "Photo search failed"
    FACE_TIMEOUT = "face_timeout", "Photo search timed out"
    REMINDER = "reminder", "Event reminder"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # A null recipient represents one campus-wide item.
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    follow = models.ForeignKey("community.Follow", null=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=24, choices=Kind.choices)
    event_key = models.CharField(max_length=160)
    target = models.JSONField(default=dict)
    title = models.CharField(max_length=220)
    body = models.CharField(max_length=320)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, db_index=True)
    read_at = models.DateTimeField(null=True)
    dismissed_at = models.DateTimeField(null=True)
    push_pending = models.BooleanField(default=True, db_index=True)
    push_after = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["recipient", "event_key"], name="unique_inbox_event"),
            models.UniqueConstraint(
                fields=["event_key"],
                condition=models.Q(recipient__isnull=True),
                name="unique_shared_inbox_event",
            ),
        ]
        indexes = [models.Index(fields=["recipient", "-created_at"], name="inbox_member_recent")]


class PublishedNotice(models.Model):
    # Preserve first-published deduplication after the inbox rows have expired.
    key = models.CharField(max_length=80, primary_key=True)


class InboxState(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    read_at = models.DateTimeField(null=True)
    dismissed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "user"], name="unique_shared_inbox_state"
            )
        ]


class LikeActor(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "actor"], name="unique_inbox_like_actor"
            )
        ]


class Preferences(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    campus = models.BooleanField(default=False)
    social = models.BooleanField(default=True)
    face_search = models.BooleanField(default=True)
    reminders = models.BooleanField(default=True)


class Device(models.Model):
    installation_id = models.UUIDField(unique=True)
    session = models.ForeignKey("accounts.AuthSession", on_delete=models.CASCADE)
    token = models.CharField(max_length=180, unique=True)
    enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)


class EventReminder(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    event = models.ForeignKey("community.Spotlight", on_delete=models.CASCADE)
    sent_for = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="unique_member_event_reminder")
        ]


class PushDelivery(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE)
    device = models.ForeignKey(Device, on_delete=models.CASCADE)
    state = models.CharField(max_length=12, default="pending")
    attempts = models.PositiveSmallIntegerField(default=0)
    next_at = models.DateTimeField(default=timezone.now, db_index=True)
    lease = models.UUIDField(null=True)
    ticket = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "device"], name="unique_push_delivery_per_device"
            )
        ]
