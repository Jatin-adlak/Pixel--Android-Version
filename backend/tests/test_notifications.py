import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AuthSession, User
from apps.accounts.services import create_session
from apps.community.models import Comment, CommentLike, Event, Follow, Publication, Spotlight
from apps.face_search.models import FaceSearchJob
from apps.face_search.terminal import finish_jobs
from apps.notifications import push
from apps.notifications.events import publication_notice
from apps.notifications.models import Device, EventReminder, Kind, Notification, PushDelivery
from apps.notifications.reminders import enqueue_due


class NotificationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            "pixel.club@sait.ac.in", "test", username="pixel", profile_completed=True
        )
        self.alice = self.member("alice")
        self.bob = self.member("bob")
        self.client = APIClient()
        self.client.force_authenticate(self.alice)
        self.now = timezone.now()
        self.event = Event.objects.create(
            title="Campus festival", starts_at=self.now, ends_at=self.now, published=True
        )
        self.post = Publication.objects.create(
            kind="post",
            author=self.owner,
            event=self.event,
            title="Festival photos",
            published=True,
        )

    def member(self, username):
        return User.objects.create_user(
            f"{username}@sait.ac.in",
            "test",
            username=username,
            display_name=username.capitalize(),
            profile_completed=True,
            email_verified=True,
        )

    def spotlight(self, starts_at):
        return Spotlight.objects.create(
            title="Auditions",
            venue="Auditorium",
            published=True,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=3),
        )

    def inbox(self):
        return self.client.get("/api/v1/notifications/").data

    def test_follow_requests_survive_cleanup_and_resolve_through_connections(self):
        self.assertEqual(self.client.put("/api/v1/members/bob/follow/").status_code, 200)
        self.client.put("/api/v1/members/bob/follow/")
        notice = Notification.objects.get(kind=Kind.FOLLOW_REQUEST)
        self.assertIsNone(notice.expires_at)
        self.assertEqual(self.client.get(f"/api/v1/notifications/{notice.pk}/").status_code, 404)
        Notification.objects.filter(pk=notice.pk).update(created_at=self.now - timedelta(days=30))
        call_command("process_notifications", verbosity=0)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.inbox()["unread_count"], 1)
        self.assertEqual(self.client.delete(f"/api/v1/notifications/{notice.pk}/").status_code, 400)
        self.assertEqual(
            self.client.put(f"/api/v1/connections/{notice.follow_id}/").status_code, 200
        )
        self.client.put(f"/api/v1/connections/{notice.follow_id}/")
        self.assertEqual(self.inbox()["count"], 0)
        accepted = Notification.objects.get(kind=Kind.FOLLOW_ACCEPTED)
        self.assertEqual(accepted.recipient, self.alice)
        self.assertIsNotNone(accepted.expires_at)

    def test_publication_is_once_excludes_owner_and_actor_and_hides_after_expiry(self):
        publication_notice(self.post, self.alice)
        publication_notice(self.post, self.alice)
        notice = Notification.objects.get(kind=Kind.POST)
        self.assertIsNone(notice.recipient)
        self.assertEqual(self.inbox()["count"], 0)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.inbox()["count"], 1)
        self.post.published = False
        self.post.save(update_fields=["published"])
        result = self.client.patch(f"/api/v1/notifications/{notice.pk}/")
        self.assertEqual(result.data["destination"]["status"], "unavailable")
        self.assertIsNotNone(result.data["read_at"])
        Notification.objects.filter(pk=notice.pk).update(expires_at=self.now - timedelta(seconds=1))
        self.assertEqual(self.inbox()["count"], 0)
        call_command("process_notifications", verbosity=0)
        self.assertFalse(Notification.objects.filter(pk=notice.pk).exists())
        self.post.published = True
        self.post.save(update_fields=["published"])
        publication_notice(self.post, self.alice)
        self.assertFalse(Notification.objects.filter(kind=Kind.POST).exists())
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.inbox()["count"], 0)

    def test_shared_notice_read_and_dismiss_are_private(self):
        publication_notice(self.post, self.owner)
        notice = Notification.objects.get(kind=Kind.POST)
        self.assertEqual(self.inbox()["results"][0]["id"], str(notice.pk))
        self.assertEqual(self.client.post("/api/v1/notifications/read-all/").status_code, 204)
        self.assertEqual(self.inbox()["unread_count"], 0)
        self.assertEqual(self.inbox()["count"], 0)
        path = f"/api/v1/notifications/{notice.pk}/"
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.inbox()["count"], 0)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.inbox()["unread_count"], 1)
        self.assertEqual(self.inbox()["results"][0]["id"], str(notice.pk))
        self.assertEqual(self.client.patch(path).data["destination"]["status"], "available")
        self.assertEqual(self.inbox()["unread_count"], 0)
        self.assertEqual(self.inbox()["count"], 0)
        self.assertTrue(Notification.objects.filter(pk=notice.pk).exists())

    def test_inbox_filters_page_matching_items_and_keep_global_unread_count(self):
        publication_notice(self.post, self.owner)
        Follow.objects.create(follower=self.bob, target=self.alice)
        comment = Comment.objects.create(publication=self.post, author=self.alice, text="Hello")
        CommentLike.objects.create(user=self.bob, comment=comment)
        for category, kind in (
            ("follow_requests", Kind.FOLLOW_REQUEST),
            ("announcements", Kind.POST),
            ("interactions", Kind.COMMENT_LIKE),
        ):
            result = self.client.get("/api/v1/notifications/", {"category": category})
            self.assertEqual([row["kind"] for row in result.data["results"]], [kind])
            self.assertEqual(result.data["unread_count"], 3)

        self.client.post("/api/v1/notifications/read-all/")
        self.assertEqual(
            {row["kind"] for row in self.inbox()["results"]},
            {Kind.FOLLOW_REQUEST, Kind.COMMENT_LIKE},
        )

    def test_comment_replies_and_grouped_likes_exclude_own_activity(self):
        parent = Comment.objects.create(publication=self.post, author=self.alice, text="Hello")
        CommentLike.objects.create(user=self.alice, comment=parent)
        Comment.objects.create(
            publication=self.post, author=self.bob, parent=parent, text="Private reply"
        )
        for actor in (self.bob, self.member("cara")):
            CommentLike.objects.get_or_create(user=actor, comment=parent)
        rows = self.inbox()["results"]
        self.assertEqual({row["kind"] for row in rows}, {Kind.COMMENT_LIKE, Kind.COMMENT_REPLY})
        like = next(row for row in rows if row["kind"] == Kind.COMMENT_LIKE)
        self.assertIn("1 other", like["body"])
        self.assertNotIn("Private reply", str(rows))
        self.assertEqual(self.client.post("/api/v1/notifications/read-all/").status_code, 204)
        self.assertEqual(self.inbox()["unread_count"], 0)

    def test_face_notification_survives_result_expiry(self):
        job = FaceSearchJob.objects.create(
            event=self.event,
            user=self.alice,
            status="processing",
            expires_at=self.now + timedelta(hours=1),
        )
        finish_jobs(
            FaceSearchJob.objects.filter(pk=job.pk, status="processing"),
            "complete",
            results=[{"id": "example"}],
            expires_at=self.now + timedelta(minutes=15),
        )
        notice = Notification.objects.get(kind=Kind.FACE_MATCHES)
        path = f"/api/v1/notifications/{notice.pk}/"
        self.assertEqual(self.client.get(path).data["destination"]["action"], "view_matches")
        FaceSearchJob.objects.filter(pk=job.pk).update(expires_at=self.now - timedelta(seconds=1))
        self.assertEqual(self.client.get(path).data["destination"]["status"], "expired")
        self.assertEqual(Notification.objects.filter(recipient=self.alice).count(), 1)

    def test_reminder_is_opt_in_and_reschedules_when_event_moves(self):
        event = self.spotlight(self.now + timedelta(days=2))
        path = f"/api/v1/spotlights/{event.pk}/reminder/"
        self.assertEqual(self.client.put(path).status_code, 200)
        self.assertEqual(enqueue_due(self.now), 0)
        self.assertEqual(enqueue_due(self.now + timedelta(days=1)), 1)
        self.assertEqual(enqueue_due(self.now + timedelta(days=1)), 0)
        event.starts_at += timedelta(hours=1)
        event.ends_at += timedelta(hours=1)
        event.save()
        self.assertEqual(enqueue_due(self.now + timedelta(days=1, hours=1)), 1)
        self.assertEqual(
            Notification.objects.filter(kind=Kind.REMINDER, recipient=self.alice).count(), 2
        )
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertFalse(EventReminder.objects.exists())

    def registered_device(self):
        auth = create_session(self.alice, "native").data
        session = AuthSession.objects.get(user=self.alice)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth['access']}")
        path = f"/api/v1/notifications/devices/{uuid.uuid4()}/"
        self.assertEqual(
            client.put(
                path, {"token": "ExpoPushToken[synthetic-android]"}, format="json"
            ).status_code,
            204,
        )
        return session

    def test_revoked_session_never_sends_queued_push(self):
        session = self.registered_device()
        Follow.objects.create(follower=self.bob, target=self.alice)
        now = timezone.now()
        push.prepare_deliveries(now)
        self.assertEqual(PushDelivery.objects.count(), 1)
        AuthSession.objects.filter(pk=session.pk).update(revoked=True)
        with patch("apps.notifications.push.expo") as provider:
            self.assertEqual(push.send_batch(now + timedelta(seconds=1)), 0)
            provider.assert_not_called()
        self.assertEqual(PushDelivery.objects.get().state, "skipped")

    def test_signing_out_unlinks_only_the_current_phone(self):
        self.registered_device()
        first_device = Device.objects.get()
        auth = create_session(self.alice, "native").data
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth['access']}")
        path = f"/api/v1/notifications/devices/{uuid.uuid4()}/"
        self.assertEqual(
            client.put(path, {"token": "ExpoPushToken[second-phone]"}, format="json").status_code,
            204,
        )
        self.assertEqual(client.post("/api/v1/auth/logout/", {}, format="json").status_code, 200)
        self.assertEqual(Device.objects.get(), first_device)

    def test_opened_campus_notice_does_not_send_a_queued_push(self):
        self.registered_device()
        self.client.patch("/api/v1/notifications/preferences/", {"campus": True}, format="json")
        publication_notice(self.post, self.owner)
        now = timezone.now()
        push.prepare_deliveries(now)
        delivery = PushDelivery.objects.get()
        self.client.patch(f"/api/v1/notifications/{delivery.notification_id}/")
        with patch("apps.notifications.push.expo") as provider:
            self.assertEqual(push.send_batch(now + timedelta(seconds=1)), 0)
            provider.assert_not_called()

    def test_ticket_and_invalid_device_receipt(self):
        self.registered_device()
        Follow.objects.create(follower=self.bob, target=self.alice)
        now = timezone.now()
        push.prepare_deliveries(now)
        with patch(
            "apps.notifications.push.expo", return_value=[{"status": "ok", "id": "ticket"}]
        ) as provider:
            self.assertEqual(push.send_batch(now + timedelta(seconds=1)), 1)
            payload = provider.call_args.args[1][0]
            self.assertEqual(set(payload["data"]), {"notification_id"})
            self.assertEqual(payload["title"], "New PIXEL update")
            self.assertEqual(payload["channelId"], "pixel-updates")
        delivery = PushDelivery.objects.get()
        self.assertEqual(delivery.state, "receipt")
        with patch(
            "apps.notifications.push.expo",
            return_value={
                "ticket": {"status": "error", "details": {"error": "DeviceNotRegistered"}}
            },
        ):
            self.assertEqual(push.check_receipts(now + timedelta(minutes=16)), 1)
        self.assertFalse(Device.objects.get().enabled)
