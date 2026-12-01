# PIXEL notifications

- `models.py` stores the inbox, first-publication keys, installation registrations, preferences, reminders and the push outbox.
- `events.py` maps app events to their title, body and destination. `signals.py` listens for follow changes, comment replies and comment likes. Publishing calls the service directly so the publisher can be excluded.
- `inbox.py` enforces visibility and resolves the current destination. `views.py` and `urls.py` expose the authenticated mobile API.
- `reminders.py` finds opted-in reminders due at 24 hours before Spotlight events. `push.py` queues deliveries and handles Expo tickets, receipts, retries and invalid devices.
- `management/commands/process_notifications.py` performs one bounded worker cycle. Schema and existing pending-request backfill are in `migrations/`.

## Mobile API

| Method and path under `/api/v1/` | Purpose |
| --- | --- |
| `GET notifications/` | Paginated inbox and global unread count. Optional `category` values are `follow_requests`, `announcements`, and `interactions`. |
| `GET notifications/{id}/` | Inbox item and resolved destination |
| `PATCH notifications/{id}/` | Mark read when tapped and resolve destination |
| `POST notifications/read-all/` | Mark visible inbox items read |
| `DELETE notifications/{id}/` | Dismiss a regular item |
| `GET/PATCH notifications/preferences/` | Read or change push categories |
| `PUT/DELETE notifications/devices/{installation_uuid}/` | Register with `{"token":"ExpoPushToken[...]" }` or remove the installation for this auth session |
| `GET/PUT/DELETE spotlights/{event_uuid}/reminder/` | Check, enable or remove an opt-in reminder |

Follow requests are accepted or declined with the existing Connections API and remain available until resolved. Existing requests are seeded without a push blast. Regular items disappear after seven days and are deleted during the next worker cycle. A match notification can still show when its short-lived results have expired.

Reading a shared campus notice hides it from that member's inbox. The campus notice remains available to other members. Personal items stay in the inbox after being read.

## Running it

Apply the notifications migrations before starting services with this code. Run `python manage.py process_notifications` from the backend as a scheduled job. Use the same command for cleanup, reminders and pushes. A sleeping host or a slow schedule can delay delivery. Avoid a seconds-level polling loop against free Neon. At deployment, measure the combined database budget and choose a schedule that fits the reminder delay you can accept. The command uses bounded work batches and does not require a paid queue.

Android push setup and validation are described in [the Android push runbook](../../../docs/android-push.md). Push sends default to off. A personal push uses generic lock-screen text, and the signed-in app opens it through the inbox API using the notification ID.
