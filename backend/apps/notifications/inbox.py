from django.conf import settings
from django.db.models import OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import User
from apps.community.models import Comment, Event, Follow, Publication, Spotlight
from apps.face_search.models import FaceSearchJob

from .models import InboxState, Kind, Notification


def inbox_for(user):
    state = InboxState.objects.filter(notification_id=OuterRef("pk"), user=user)
    items = (
        Notification.objects.filter(Q(recipient=user) | Q(recipient__isnull=True))
        .exclude(recipient__isnull=True, actor=user)
        .filter(
            Q(expires_at__gt=timezone.now())
            | Q(kind=Kind.FOLLOW_REQUEST, follow__accepted=False, follow__mandatory=False)
        )
        .annotate(
            viewer_read_at=Coalesce("read_at", Subquery(state.values("read_at")[:1])),
            viewer_dismissed_at=Coalesce(
                "dismissed_at", Subquery(state.values("dismissed_at")[:1])
            ),
        )
        .filter(viewer_dismissed_at__isnull=True)
    )
    return items.none() if user.email == settings.MAIN_ADMIN_EMAIL else items


def inbox_item(item):
    return {
        "id": str(item.pk),
        "kind": item.kind,
        "title": item.title,
        "body": item.body,
        "created_at": item.created_at,
        "read_at": item.viewer_read_at,
        "pending_request": item.kind == Kind.FOLLOW_REQUEST,
        "follow_request_id": item.follow_id,
    }


def resolve(item, now=None):
    now = now or timezone.now()
    target = item.target
    kind, pk = target["type"], target["id"]
    if kind == "follow_request":
        available = Follow.objects.filter(
            pk=pk, target_id=item.recipient_id, accepted=False, mandatory=False
        ).exists()
    elif kind == "profile":
        user = User.objects.filter(
            pk=pk, is_active=True, email_verified=True, profile_completed=True
        ).first()
        return (
            {**target, "username": user.username, "status": "available"}
            if user
            else {"status": "unavailable"}
        )
    elif kind == "gallery":
        available = Event.objects.filter(pk=pk, published=True, spotlight=False).exists()
    elif kind == "spotlight":
        events = Spotlight.objects.filter(pk=pk, published=True, ends_at__gte=now)
        if item.kind == Kind.REMINDER:
            events = events.filter(starts_at=target["starts_at"], starts_at__gt=now)
        available = events.exists()
    elif kind in {"publication", "comment"}:
        publications = Publication.objects.filter(
            published=True, available=True, event__published=True
        )
        available = (
            publications.filter(pk=pk).exists()
            if kind == "publication"
            else Comment.objects.filter(
                pk=pk, publication_id=target["publication_id"], publication__in=publications
            ).exists()
        )
    elif kind == "face_search":
        job = FaceSearchJob.objects.filter(
            pk=pk, user_id=item.recipient_id, event__published=True
        ).first()
        if not job:
            return {"status": "unavailable"}
        if item.kind == Kind.FACE_MATCHES:
            if job.status == "complete" and job.expires_at > now:
                return {
                    **target,
                    "status": "available",
                    "action": "view_matches",
                    "expires_at": job.expires_at,
                }
            return {
                **target,
                "status": "expired",
                "action": "try_again",
                "message": "Results expired. Start a new search to find your photos again.",
            }
        return {**target, "status": "available", "action": "try_again"}
    else:
        available = False
    return (
        {**target, "status": "available"}
        if available
        else {"status": "unavailable", "message": "This item is no longer available."}
    )
