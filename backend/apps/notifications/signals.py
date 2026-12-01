from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from apps.community.models import Comment, CommentLike, Follow

from .events import comment_like, comment_reply, follow_notice


@receiver(pre_save, sender=Follow)
def remember_follow_status(sender, instance, raw=False, **kwargs):
    instance._was_accepted = bool(
        not raw
        and not instance.mandatory
        and instance.pk
        and instance.accepted
        and sender.objects.filter(pk=instance.pk, accepted=True).exists()
    )


@receiver(post_save, sender=Follow)
def on_follow_save(sender, instance, created, raw=False, **kwargs):
    if not raw:
        follow_notice(
            instance,
            created=created,
            accepted_now=not created and instance.accepted and not instance._was_accepted,
        )


@receiver(post_save, sender=Comment)
def on_reply(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        comment_reply(instance)


@receiver(post_save, sender=CommentLike)
def on_comment_like(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        comment_like(instance)
