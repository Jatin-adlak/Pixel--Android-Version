from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from apps.notifications import push
from apps.notifications.models import Device, Notification
from apps.notifications.reminders import enqueue_due


class Command(BaseCommand):
    help = "Enqueue due reminders, clear expired inbox items and process one bounded push cycle."

    def handle(self, *args, **options):
        now = timezone.now()
        expired, _ = Notification.objects.filter(expires_at__lte=now).delete()
        Device.objects.filter(
            Q(session__revoked=True)
            | Q(session__expires_at__lte=now)
            | Q(session__user__is_active=False)
        ).delete()
        reminders = enqueue_due(now)
        prepared = sent = receipts = 0
        if settings.PIXEL_PUSH_ENABLED:
            prepared = push.prepare_deliveries(now)
            sent = push.send_batch(now)
            receipts = push.check_receipts(now)
        self.stdout.write(
            f"Cleanup removed {expired} rows; reminders {reminders}; "
            f"prepared {prepared}; push attempted {sent}; receipts queried {receipts}."
        )
