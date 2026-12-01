from itertools import islice

from django.conf import settings
from django.db import migrations


def load_existing_state(apps, schema_editor):
    alias = schema_editor.connection.alias
    Notice = apps.get_model("notifications", "Notification")
    Published = apps.get_model("notifications", "PublishedNotice")
    Event = apps.get_model("community", "Event")
    Spotlight = apps.get_model("community", "Spotlight")
    Publication = apps.get_model("community", "Publication")
    Follow = apps.get_model("community", "Follow")

    groups = (
        ("gallery", Event.objects.using(alias).filter(published=True, spotlight=False)),
        ("announcement", Spotlight.objects.using(alias).filter(published=True)),
        ("post", Publication.objects.using(alias).filter(published=True, kind="post")),
        ("moment", Publication.objects.using(alias).filter(published=True, kind="moment")),
    )
    for kind, records in groups:
        ids = records.values_list("pk", flat=True).iterator(chunk_size=500)
        while batch := list(islice(ids, 500)):
            Published.objects.using(alias).bulk_create(
                [Published(key=f"published:{kind}:{pk}") for pk in batch],
                ignore_conflicts=True,
            )

    pending = (
        Follow.objects.using(alias)
        .filter(
            accepted=False,
            mandatory=False,
            target__is_active=True,
            target__email_verified=True,
            target__profile_completed=True,
        )
        .exclude(target__email=settings.MAIN_ADMIN_EMAIL)
        .select_related("follower")
        .iterator(chunk_size=500)
    )
    while batch := list(islice(pending, 500)):
        notices = []
        for follow in batch:
            follower = follow.follower
            name = follower.display_name or (
                f"@{follower.username}" if follower.username else "A PIXEL member"
            )
            notices.append(
                Notice(
                    recipient_id=follow.target_id,
                    actor_id=follow.follower_id,
                    follow_id=follow.pk,
                    kind="follow_request",
                    event_key=f"follow-request:{follow.pk}",
                    title="New follow request",
                    body=f"{name} requested to follow you.",
                    target={"type": "follow_request", "id": str(follow.pk)},
                    created_at=follow.created_at,
                    push_pending=False,
                )
            )
        Notice.objects.using(alias).bulk_create(notices, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]

    operations = [migrations.RunPython(load_existing_state, migrations.RunPython.noop)]
