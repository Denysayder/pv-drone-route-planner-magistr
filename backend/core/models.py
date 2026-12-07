import uuid
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.contrib.gis.db import models
from django.db.models.functions import Lower, Trim

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=150)
    role = models.CharField(max_length=8, choices=[("ADMIN", "ADMIN"), ("OPERATOR", "OPERATOR")], default="OPERATOR")
    is_active = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=False)
    auth_version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = UserManager()
    USERNAME_FIELD = "email"
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(email=Lower(Trim("email"))), name="normalized_email"), models.UniqueConstraint(Lower("email"), name="unique_lower_email"), models.CheckConstraint(condition=models.Q(role__in=["ADMIN", "OPERATOR"]), name="valid_role")]

class UserSession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    session = models.OneToOneField("sessions.Session", on_delete=models.CASCADE, primary_key=True)

class AuthAttempt(models.Model):
    key = models.CharField(max_length=300, primary_key=True)
    started_at = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)

class ProductPackage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=150)
    version = models.PositiveIntegerField(default=1)
    requirements = models.JSONField(default=dict)
    active = models.BooleanField(default=True)

class DroneProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=150)
    version = models.PositiveIntegerField(default=1)
    camera = models.JSONField(null=True, default=None)
    provenance = models.TextField()
    planning_enabled = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

class Plant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=150)
    active = models.BooleanField(default=True)
    timezone = models.CharField(max_length=64, default="UTC")
    location = models.PointField(srid=4326, null=True, blank=True)
    provenance = models.TextField()
    mounting_settings = models.JSONField(null=True, default=None, blank=True)
    mounting_version = models.PositiveIntegerField(default=0)
    packages = models.ManyToManyField(ProductPackage)
    drones = models.ManyToManyField(DroneProfile)

class Analysis(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plant = models.ForeignKey(Plant, on_delete=models.PROTECT)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name="analyses")
    updated_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="updated_analyses")
    name = models.CharField(max_length=180)
    acquisition_date = models.DateField()
    lifecycle_state = models.CharField(max_length=20, default="EMPTY", choices=[(s,s) for s in ["EMPTY", "UPLOADING", "DATA_COMPLETE", "VERIFIED", "PROCESSING", "FINISHED"]])
    collection_open = models.BooleanField(default=True)
    package_snapshots = models.JSONField()
    drone_snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-created_at", "id"]

class PlantGeometryVersion(models.Model):
    plant = models.ForeignKey(Plant, on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    geometry = models.JSONField()
    creator = models.ForeignKey(User, on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["plant", "version"], name="unique_plant_geometry_version")]

class Campaign(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(Analysis, on_delete=models.PROTECT)
    name = models.CharField(max_length=180)
    start_date = models.DateField()
    timezone = models.CharField(max_length=64)
    revision = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=32, default="PLANNER_UNAVAILABLE")
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)
    input_snapshot = models.JSONField()
    input_hash = models.CharField(max_length=64)
    idempotency_key = models.UUIDField()
    request_hash = models.CharField(max_length=64)
    selected = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [models.UniqueConstraint(fields=["created_by", "idempotency_key"], name="campaign_idempotency"), models.UniqueConstraint(fields=["analysis"], condition=models.Q(selected=True), name="one_selected_campaign_per_analysis")]

class CampaignInputVersion(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField()
    snapshot = models.JSONField()
    input_hash = models.CharField(max_length=64)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "revision"], name="campaign_input_version")]

class EvaluationBatch(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE)
    local_id = models.UUIDField()
    name = models.CharField(max_length=150)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "local_id"], name="batch_local_id")]

class FlightArea(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE)
    local_id = models.UUIDField()
    name = models.CharField(max_length=150)
    polygon = models.PolygonField(srid=4326)
    vertices = models.JSONField()
    selected_edge = models.JSONField(null=True)
    purpose = models.CharField(max_length=10)
    evaluation_batch = models.ForeignKey(EvaluationBatch, null=True, on_delete=models.PROTECT)
    profile_reference = models.JSONField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "local_id"], name="area_local_id")]

class ExclusionZone(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE)
    local_id = models.UUIDField()
    name = models.CharField(max_length=150)
    polygon = models.PolygonField(srid=4326)
    source = models.CharField(max_length=30, default="user_drawn_or_imported")

class Takeoff(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE)
    local_id = models.UUIDField()
    name = models.CharField(max_length=150)
    point = models.PointField(srid=4326)

class Job(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="jobs")
    input_version = models.PositiveIntegerField()
    input_hash = models.CharField(max_length=64)
    kind = models.CharField(max_length=30, default="PLAN_CAMPAIGN")
    state = models.CharField(max_length=30, default="PENDING_DISPATCH")
    attempts = models.PositiveIntegerField(default=0)
    lease_until = models.DateTimeField(null=True)
    error_code = models.CharField(max_length=80, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "input_version"], name="job_campaign_revision")]


class CampaignResult(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="results")
    revision = models.PositiveIntegerField()
    input_hash = models.CharField(max_length=64)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "revision"], name="one_result_per_revision")]

class Route(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    result = models.ForeignKey(CampaignResult, on_delete=models.CASCADE, related_name="routes")
    snapshot = models.JSONField()
    deleted_at = models.DateTimeField(null=True)


class ForecastCache(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    payload = models.JSONField()
    fetched_at = models.DateTimeField()
