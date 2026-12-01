from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.community.models import Event, Publication, Spotlight

from .models import Kind, LikeActor, Notification, PublishedNotice

RETENTION = timedelta(days=7)
REMINDER_LEAD = timedelta(hours=24)


def actor_name(actor):
    return actor.display_name or (f"@{actor.username}" if actor.username else "A PIXEL member")


def notify(user, kind, key, title, body, target, *, actor=None, follow=None, delay=0):
    if (
        user.email == settings.MAIN_ADMIN_EMAIL
        or not (user.is_active and user.email_verified and user.profile_completed)
        or (actor and actor.pk == user.pk)
    ):
        return None
    now = timezone.now()
    item, _ = Notification.objects.get_or_create(
        recipient=user,
        event_key=key,
        defaults={
            "actor": actor,
            "follow": follow,
            "kind": kind,
            "title": title,
            "body": body,
            "target": target,
            "expires_at": None if follow else now + RETENTION,
            "push_after": now + timedelta(seconds=delay),
        },
    )
    return item


@transaction.atomic
def publication_notice(item, actor, *, was_published=False):
    if not getattr(item, "published", False) or was_published:
        return
    if isinstance(item, Spotlight):
        kind, title, body = (
            Kind.ANNOUNCEMENT,
            "New campus announcement",
            f"{item.title}. See the details in Spotlight.",
        )
        target = {"type": "spotlight", "id": str(item.pk)}
    elif isinstance(item, Event) and not item.spotlight:
        kind, title, body = (
            Kind.GALLERY,
            f"New gallery: {item.title}",
            "Event photos are ready to browse.",
        )
        target = {"type": "gallery", "id": str(item.pk)}
    elif isinstance(item, Publication) and item.available and item.event.published:
        if item.kind == Publication.Kind.POST:
            kind, title, body = (
                Kind.POST,
                "New post from PIXEL",
                f"{item.title} is now in your feed.",
            )
        elif item.kind == Publication.Kind.MOMENT:
            kind, title, body = Kind.MOMENT, "New Moment from PIXEL", f"Watch {item.title}."
        else:
            return
        target = {"type": "publication", "id": str(item.pk)}
    else:
        return
    key = f"published:{kind}:{item.pk}"
    _, created = PublishedNotice.objects.get_or_create(pk=key)
    if not created:
        return
    Notification.objects.create(
        actor=actor,
        kind=kind,
        event_key=key,
        title=title,
        body=body,
        target=target,
        expires_at=timezone.now() + RETENTION,
    )


def follow_notice(follow, *, created, accepted_now):
    if follow.mandatory:
        return
    if created and not follow.accepted:
        follower = follow.follower
        notify(
            follow.target,
            Kind.FOLLOW_REQUEST,
            f"follow-request:{follow.pk}",
            "New follow request",
            f"{actor_name(follower)} requested to follow you.",
            {"type": "follow_request", "id": str(follow.pk)},
            actor=follower,
            follow=follow,
        )
    elif accepted_now:
        Notification.objects.filter(follow=follow).delete()
        notify(
            follow.follower,
            Kind.FOLLOW_ACCEPTED,
            f"follow-accepted:{follow.pk}",
            "Follow request accepted",
            f"{actor_name(follow.target)} accepted your follow request.",
            {"type": "profile", "id": str(follow.target_id)},
            actor=follow.target,
        )


def comment_reply(comment):
    if comment.parent_id:
        notify(
            comment.parent.author,
            Kind.COMMENT_REPLY,
            f"comment-reply:{comment.pk}",
            "New reply to your comment",
            f"{actor_name(comment.author)} replied to your comment on {comment.publication.title}.",
            {
                "type": "comment",
                "id": str(comment.pk),
                "publication_id": str(comment.publication_id),
            },
            actor=comment.author,
        )


@transaction.atomic
def comment_like(reaction):
    comment, actor = reaction.comment, reaction.user
    key = f"comment-like:{comment.pk}:{timezone.localdate().isoformat()}"
    item = notify(
        comment.author,
        Kind.COMMENT_LIKE,
        key,
        "Someone liked your comment",
        f"{actor_name(actor)} liked your comment on {comment.publication.title}.",
        {"type": "comment", "id": str(comment.pk), "publication_id": str(comment.publication_id)},
        actor=actor,
        delay=60,
    )
    if item is None:
        return
    item = Notification.objects.select_for_update().get(pk=item.pk)
    _, added = LikeActor.objects.get_or_create(notification=item, actor=actor)
    if not added:
        return
    others = LikeActor.objects.filter(notification=item).count() - 1
    if others:
        label = "other" if others == 1 else "others"
        item.title = "Your comment has new likes"
        item.body = f"{actor_name(item.actor or actor)} and {others} {label} liked your comment on {comment.publication.title}."
        item.read_at = None
        item.save(update_fields=["title", "body", "read_at"])


def face_search_notice(job, status, *, matched=False):
    if not job.event.published:
        return
    title = job.event.title
    if status == "complete" and matched:
        kind, heading, body = (
            Kind.FACE_MATCHES,
            "Your photo search is ready",
            f"PIXEL found possible matches in {title}.",
        )
    elif status == "complete":
        kind, heading, body = (
            Kind.FACE_NO_MATCHES,
            "Your photo search is complete",
            f"PIXEL couldn’t find a confident match in {title}.",
        )
    elif status == "expired":
        kind, heading, body = (
            Kind.FACE_TIMEOUT,
            "Your photo search took too long",
            f"Open {title} to start a new search.",
        )
    else:
        kind, heading, body = (
            Kind.FACE_FAILED,
            "Your photo search couldn’t finish",
            f"Open {title} to try again.",
        )
    notify(
        job.user,
        kind,
        f"face-finished:{job.pk}",
        heading,
        body,
        {"type": "face_search", "id": str(job.pk), "event_id": str(job.event_id)},
    )
