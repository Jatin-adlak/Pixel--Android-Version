from django.db import transaction

from apps.notifications.events import face_search_notice


@transaction.atomic
def finish_jobs(queryset, status, **updates):
    jobs = queryset.select_for_update(of=("self",)).select_related("user", "event")
    for job in jobs:
        if queryset.filter(pk=job.pk).update(status=status, **updates) and job.status in {
            "queued",
            "processing",
        }:
            face_search_notice(job, status, matched=bool(updates.get("results")))
