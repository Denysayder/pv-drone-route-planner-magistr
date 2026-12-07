from datetime import timedelta
from celery import shared_task
from django.contrib.sessions.models import Session
from django.utils import timezone
from .models import AuthAttempt

@shared_task
def cleanup_auth():
    Session.objects.filter(expire_date__lt=timezone.now()).delete()
    AuthAttempt.objects.filter(started_at__lt=timezone.now() - timedelta(days=1)).delete()

from .planning import dispatch_pending, run_planner  # Celery autodiscovery
