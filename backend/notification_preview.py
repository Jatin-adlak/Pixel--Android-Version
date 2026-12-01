"""Run the desktop inbox against synthetic, loopback-only data."""

import os
import secrets
import sys
from datetime import timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
PREVIEW = BACKEND / ".local" / "notification-preview"
ORIGIN = "http://127.0.0.1:8003"
WEB = "http://127.0.0.1:8083"


def seed():
    from django.conf import settings
    from django.db import transaction
    from django.utils import timezone

    from apps.accounts.models import User
    from apps.community.models import Comment, CommentLike, Event, Follow, Publication, Spotlight
    from apps.face_search.models import FaceSearchJob
    from apps.face_search.storage import source_key
    from apps.face_search.terminal import finish_jobs
    from apps.notifications.events import publication_notice
    from apps.notifications.models import EventReminder
    from apps.notifications.reminders import enqueue_due

    with transaction.atomic():
        if User.objects.filter(username="previewalice").exists():
            return
        demo_password = "-".join(("PIXEL", "local", "preview", "2026"))
        owner = User.objects.create_superuser(
            settings.MAIN_ADMIN_EMAIL, demo_password, username="pixel", profile_completed=True
        )
        alice, bob = [
            User.objects.create_user(
                f"preview{name.lower()}@sait.ac.in",
                demo_password,
                username=f"preview{name.lower()}",
                display_name=f"Preview {name}",
                profile_completed=True,
                email_verified=True,
            )
            for name in ("Alice", "Bob")
        ]
        now = timezone.now()
        cover = f"{ORIGIN}/static/preview/pixel-logo.png"
        sample_video = "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"
        gallery = Event.objects.create(
            title="Preview campus festival",
            tag="Cultural",
            venue="Campus",
            description="Sample gallery for inbox testing.",
            cover_url=cover,
            starts_at=now - timedelta(days=2),
            ends_at=now - timedelta(days=1),
            published=True,
        )
        spotlight = Spotlight.objects.create(
            title="Preview campus auditions",
            tag="Cultural",
            venue="Auditorium",
            description="Sample upcoming event for inbox testing.",
            cover_url=cover,
            starts_at=now + timedelta(hours=24),
            ends_at=now + timedelta(hours=27),
            published=True,
        )
        Spotlight.objects.create(
            title="Preview photography workshop",
            tag="Technical",
            venue="Campus",
            description="Use this event to set and cancel your own reminder.",
            cover_url=cover,
            starts_at=now + timedelta(days=3),
            ends_at=now + timedelta(days=3, hours=2),
            published=True,
        )
        post, moment, photo = [
            Publication.objects.create(
                kind=kind,
                author=owner,
                event=gallery,
                title=f"Preview {kind}",
                caption="Synthetic inbox preview content.",
                tag="Cultural",
                published=True,
                cover_url=cover,
                preview_url=sample_video if kind == "moment" else cover,
                original_url=sample_video if kind == "moment" else cover,
            )
            for kind in ("post", "moment", "photo")
        ]
        for item in (spotlight, gallery, post, moment):
            publication_notice(item, owner)
        Follow.objects.create(follower=bob, target=alice)
        accepted = Follow.objects.create(follower=alice, target=bob)
        accepted.accepted = True
        accepted.save(update_fields=["accepted"])
        comment = Comment.objects.create(publication=post, author=alice, text="A preview comment.")
        CommentLike.objects.create(comment=comment, user=bob)
        Comment.objects.create(
            publication=post, author=bob, parent=comment, text="A preview reply."
        )
        matches = [{"id": str(photo.pk), "source_key": source_key(photo)}]
        for status, results in (
            ("complete", matches),
            ("complete", []),
            ("failed", []),
            ("expired", []),
        ):
            job = FaceSearchJob.objects.create(
                event=gallery, user=alice, status="processing", expires_at=now + timedelta(hours=1)
            )
            finish_jobs(
                FaceSearchJob.objects.filter(pk=job.pk),
                status,
                results=results,
                expires_at=now + timedelta(hours=2) if results else now,
            )
        EventReminder.objects.create(event=spotlight, user=alice)
        enqueue_due(now)


def main():
    PREVIEW.mkdir(parents=True, exist_ok=True)
    key_file = PREVIEW / "django-key"
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    os.environ.update(
        {
            "PYTHON_DOTENV_DISABLED": "1",
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "DJANGO_DEBUG": "true",
            "DJANGO_SECRET_KEY": key_file.read_text(encoding="utf-8"),
            "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1",
            "DATABASE_URL": "",
            "SQLITE_DATABASE_PATH": str(PREVIEW / "inbox.sqlite3"),
            "PIXEL_CACHE_URL": "",
            "PIXEL_PUSH_ENABLED": "false",
            "BACKEND_URL": ORIGIN,
            "FRONTEND_URL": WEB,
            "CORS_ALLOWED_ORIGINS": WEB,
            "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
            "GOOGLE_CLIENT_ID": "",
            "GOOGLE_CLIENT_SECRET": "",
            "GOOGLE_DRIVE_CREDENTIALS_FILE": "",
        }
    )
    import django
    from django.conf import settings
    from django.core.management import call_command

    settings.BASE_DIR = PREVIEW
    settings.STATICFILES_DIRS = [
        ("preview", BACKEND.parent / "frontend" / "assets" / "images"),
    ]
    django.setup()
    call_command("migrate", interactive=False)
    seed()
    if "--process" in sys.argv[1:]:
        call_command("process_notifications")
    elif "--seed-only" not in sys.argv[1:]:
        call_command("runserver", "127.0.0.1:8003", use_reloader=False)


if __name__ == "__main__":
    main()
