from collections.abc import Mapping
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from rest_framework import serializers
from .models import User, Analysis, ProductPackage, DroneProfile, Plant
from .api import Problem

class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            raise Problem("BAD_REQUEST", "Очікується об’єкт JSON.", 400)
        extra = set(data) - set(self.fields)
        if extra:
            raise Problem("UNKNOWN_FIELDS", "Непідтримувані поля.", fields={k: "Не дозволено." for k in extra})
        return super().to_internal_value(data)

class RegisterSerializer(StrictSerializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(min_length=15, max_length=128, trim_whitespace=False)
    def validate_email(self, value):
        return value.strip().lower()
    def validate(self, attrs):
        password_check(attrs["password"], User(email=attrs["email"], name=attrs["name"]))
        return attrs

def password_check(password, user):
    if not 15 <= len(password) <= 128:
        raise Problem("INVALID_PASSWORD", "Пароль має містити 15–128 символів.")
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise Problem("INVALID_PASSWORD", " ".join(exc.messages))

class UserSerializer(serializers.ModelSerializer):
    isActive = serializers.BooleanField(source="is_active")
    mustChangePassword = serializers.BooleanField(source="must_change_password")
    class Meta:
        model = User
        fields = ["id", "name", "email", "role", "isActive", "mustChangePassword", "created_at"]

class PackageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductPackage
        fields = ["id", "code", "title", "version", "requirements"]

class DroneSerializer(serializers.ModelSerializer):
    class Meta:
        model = DroneProfile
        fields = ["id", "code", "title", "version", "camera", "provenance", "planning_enabled"]

class PlantSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()
    is_default = serializers.SerializerMethodField()
    def get_location(self, obj):
        return list(obj.location.coords) if obj.location else None
    def get_is_default(self, obj):
        from django.conf import settings
        return bool(settings.DEFAULT_PLANT_CODE and obj.code == settings.DEFAULT_PLANT_CODE)
    default_drone_id = serializers.SerializerMethodField()
    def get_default_drone_id(self, obj):
        from .drone_catalog import real_profile
        drone = real_profile(obj)
        return str(drone.id) if drone else None
    packages = serializers.SerializerMethodField()
    drones = serializers.SerializerMethodField()
    def get_packages(self, obj):
        return PackageSerializer(obj.packages.filter(active=True), many=True).data
    def get_drones(self, obj):
        return DroneSerializer(obj.drones.filter(active=True), many=True).data
    class Meta:
        model = Plant
        fields = ["id", "code", "name", "active", "timezone", "provenance", "location", "is_default", "packages", "drones", "default_drone_id"]

class AnalysisSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="owner.name")
    class Meta:
        model = Analysis
        fields = ["id", "plant", "owner", "author", "name", "acquisition_date", "lifecycle_state", "collection_open", "package_snapshots", "drone_snapshot", "created_at", "updated_at"]

class CreateAnalysisSerializer(StrictSerializer):
    acquisition_date = serializers.DateField()
    # Optional compatibility input for older clients; the application no longer selects packages.
    package_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=True, default=list)
    drone_profile_id = serializers.UUIDField()
    auto_campaign = serializers.BooleanField(default=False)

class UpdateAnalysisSerializer(StrictSerializer):
    name = serializers.CharField(max_length=180, required=False)
    acquisition_date = serializers.DateField(required=False)

class UpdateUserSerializer(StrictSerializer):
    role = serializers.ChoiceField(choices=["ADMIN", "OPERATOR"], required=False)
    isActive = serializers.BooleanField(required=False)

class LoginSerializer(StrictSerializer):
    email = serializers.EmailField()
    password = serializers.CharField(max_length=128, trim_whitespace=False)

class ChangePasswordSerializer(StrictSerializer):
    currentPassword = serializers.CharField(max_length=128, trim_whitespace=False)
    newPassword = serializers.CharField(max_length=128, trim_whitespace=False)
