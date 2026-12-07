"""Durable dispatch and revision/lease guards. Solver plugs in at plan()."""
from datetime import timedelta
import logging
from concurrent.futures import ThreadPoolExecutor
from django.db import close_old_connections
from celery import shared_task
from django.db import transaction
from django.utils import timezone
from .models import Campaign, Job, Analysis, CampaignResult, Route
from dataclasses import asdict

from .planner_contract import PlannerInput, PlannerResult


def plan(value: PlannerInput) -> PlannerResult:
    from .solver import plan as solve
    return solve(value)


_publisher = ThreadPoolExecutor(max_workers=2, thread_name_prefix="campaign-dispatch")

def enqueue_after_commit(job_id):
    # Broker reconnect must never block the HTTP response. The durable DB row is
    # also swept by the dispatcher service, even if this process exits here.
    def publish():
        close_old_connections()
        try:
            dispatch_job(job_id)
        finally:
            close_old_connections()
    _publisher.submit(publish)


def dispatch_job(job_id):
    # Claim before publishing; delivery-before-ack and duplicated delivery are safe.
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        now = timezone.now()
        if job.state in ("BLOCKED", "FAILED", "SUCCEEDED", "CANCELLED") or (job.lease_until and job.lease_until > now): return
        job.state, job.lease_until = "QUEUED", now + timedelta(seconds=60)
        job.attempts += 1
        job.save()
    try:
        run_planner.apply_async(args=[str(job.id)], retry=False)
    except Exception:
        logging.getLogger(__name__).warning("Broker unavailable; job %s remains durable", job_id)
        Job.objects.filter(pk=job_id, state="QUEUED", lease_until=job.lease_until).update(state="PENDING_DISPATCH", lease_until=None, error_code="BROKER_UNAVAILABLE")

@shared_task
def dispatch_pending():
    from django.db.models import Q
    ids = Job.objects.filter(Q(state="PENDING_DISPATCH") | Q(state__in=["QUEUED", "RUNNING"], lease_until__lte=timezone.now())).values_list("id", flat=True)[:100]
    for pk in list(ids): dispatch_job(str(pk))

@shared_task(soft_time_limit=150, time_limit=180)
def run_planner(job_id):
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        c = Campaign.objects.get(pk=job.campaign_id)
        if job.state in ("BLOCKED", "FAILED", "SUCCEEDED", "CANCELLED"): return
        if job.state == "RUNNING" and job.lease_until and job.lease_until > timezone.now(): return
        if (c.revision, c.input_hash) != (job.input_version, job.input_hash):
            job.state, job.error_code = "CANCELLED", "STALE_REVISION"
            job.save()
            return
        job.state, job.lease_until = "RUNNING", timezone.now() + timedelta(minutes=5)
        job.save()
        lease = job.lease_until
        value = PlannerInput(str(c.id), c.revision, c.input_hash, c.input_snapshot)
    try:
        result = plan(value)
    except Exception:
        logging.getLogger(__name__).exception("Planner failed for job %s", job_id)
        result = PlannerResult(value.campaign_id, value.revision, value.input_hash, "FAILED", error_code="PLANNER_ERROR", error_message="Розрахунок не виконано. Повторіть спробу або відредагуйте польотну кампанію.")
    with transaction.atomic():
        # Lock order matches HTTP update: campaign then job.
        Analysis.objects.select_for_update().get(pk=c.analysis_id)
        c = Campaign.objects.select_for_update().get(pk=value.campaign_id)
        job = Job.objects.select_for_update().get(pk=job_id)
        if job.lease_until != lease or job.state != "RUNNING": return
        if result.campaign_id != value.campaign_id or (c.revision, c.input_hash) != (result.revision, result.input_hash):
            job.state, job.error_code = "CANCELLED", "STALE_REVISION"
        else:
            job.state, job.error_code = result.status, result.error_code
            job.error_message = result.error_message
            if result.status == 'SUCCEEDED':
                published, created = CampaignResult.objects.get_or_create(campaign=c, revision=c.revision,
                    defaults={'input_hash': c.input_hash, 'snapshot': asdict(result)})
                if created:
                    Route.objects.bulk_create([Route(id=r.id, result=published, snapshot=asdict(r)) for r in result.routes])
                c.status = 'READY'
                if not Campaign.objects.filter(analysis=c.analysis, selected=True).exists(): c.selected = True
            else:
                c.status = 'FAILED' if result.status == 'FAILED' else 'BLOCKED'
            c.save(update_fields=['status','selected'])
        job.lease_until = None
        job.save()
