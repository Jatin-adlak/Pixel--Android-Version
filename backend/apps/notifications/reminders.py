from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .events import REMINDER_LEAD, notify
from .models import EventReminder, Kind


@transaction.atomic
def enqueue_due(now=None, limit=100):
    now = now or timezone.now()
    due = (
        EventReminder.objects.filter(
            event__published=True,
            event__starts_at__gt=now,
            event__starts_at__lte=now + REMINDER_LEAD,
        )
        .exclude(sent_for=F("event__starts_at"))
        .select_related("event", "user")
        .select_for_update(of=("self",), skip_locked=True)
        .order_by("event__starts_at", "pk")[:limit]
    )
    count = 0
    for reminder in due:
        event = reminder.event
        start = timezone.localtime(event.starts_at)
        time = start.strftime("%I:%M %p").lstrip("0")
        heading = "Tomorrow" if start.date() > timezone.localdate(now) else "Upcoming"
        notify(
            reminder.user,
            Kind.REMINDER,
            f"reminder:{event.pk}:{event.starts_at.isoformat()}",
            f"{heading}: {event.title}",
            f"Starts at {time}" + (f" at {event.venue}." if event.venue else "."),
            {"type": "spotlight", "id": str(event.pk), "starts_at": event.starts_at.isoformat()},
        )
        reminder.sent_for = event.starts_at
        reminder.save(update_fields=["sent_for"])
        count += 1
    return count
