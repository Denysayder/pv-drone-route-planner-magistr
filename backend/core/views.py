from datetime import timedelta
import uuid
from django.contrib.auth import authenticate, login, logout
from django.contrib.sessions.models import Session
from django.db import transaction, IntegrityError, connection
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.db.models import Q
from .models import User, UserSession, Plant, Analysis
from .api import Problem, Pagination, admin_lock, revoke, limit_auth
from .serializers import *

def checked(cls, data):
    serializer = cls(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data

def page(request, queryset, serializer):
    paginator = Pagination()
    return paginator.get_paginated_response(serializer(paginator.paginate_queryset(queryset, request), many=True).data)

def require_admin(user):
    if not user.is_active or user.role != "ADMIN":
        raise Problem("FORBIDDEN", "Потрібен доступ адміністратора.", 403)

def visible(user):
    qs = Analysis.objects.select_related("owner", "plant")
    return qs if user.role == "ADMIN" else qs.filter(owner=user)

class CsrfView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def get(self, request):
        return Response({"csrfToken": get_token(request)})

@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def post(self, request):
        limit_auth(request)
        data = checked(RegisterSerializer, request.data)
        try:
            with transaction.atomic():
                user = User.objects.create_user(**data)
        except IntegrityError:
            raise Problem("EMAIL_TAKEN", "Цю електронну адресу вже зареєстровано.", 409)
        return Response(UserSerializer(user).data, status=201)

@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def post(self, request):
        limit_auth(request)
        data = checked(LoginSerializer, request.data)
        user = authenticate(request, email=data["email"].strip().lower(), password=data["password"])
        if user is None:
            raise Problem("INVALID_CREDENTIALS", "Неправильна електронна адреса або пароль.", 401)
        with transaction.atomic():
            current = User.objects.select_for_update().get(pk=user.pk)
            if not current.is_active or current.password != user.password:
                raise Problem("INVALID_CREDENTIALS", "Неправильна електронна адреса або пароль.", 401)
            login(request, current, backend="django.contrib.auth.backends.ModelBackend")
            request.session["auth_version"] = current.auth_version
            request.session.set_expiry(timezone.now() + timedelta(hours=8))
            request.session.save()
            UserSession.objects.update_or_create(session_id=request.session.session_key, defaults={"user": current})
        return Response(UserSerializer(current).data)

class MeView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        return Response(UserSerializer(request.user).data)

@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def post(self, request):
        logout(request)
        return Response(status=204)

class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        data = checked(ChangePasswordSerializer, request.data)
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=request.user.pk)
            if not user.check_password(data["currentPassword"]):
                raise Problem("INVALID_PASSWORD", "Поточний пароль неправильний.")
            password_check(data["newPassword"], user)
            user.set_password(data["newPassword"])
            user.must_change_password = False
            revoke(user)
            logout(request)
        return Response(status=204)

class UsersView(APIView):
    def get(self, request):
        require_admin(request.user)
        return page(request, User.objects.order_by("email"), UserSerializer)

class UserView(APIView):
    def patch(self, request, pk):
        require_admin(request.user)
        data = checked(UpdateUserSerializer, request.data)
        with transaction.atomic():
            admin_lock()
            require_admin(User.objects.get(pk=request.user.pk))
            user = get_object_or_404(User.objects.select_for_update(), pk=pk)
            role = data.get("role", user.role)
            active = data.get("isActive", user.is_active)
            if user.role == "ADMIN" and user.is_active and (role != "ADMIN" or not active):
                if not User.objects.filter(role="ADMIN", is_active=True).exclude(pk=pk).exists():
                    raise Problem("LAST_ADMIN", "Потрібен принаймні один активний адміністратор.", 409)
            if user.pk == request.user.pk and (role != user.role or active != user.is_active):
                raise Problem("SELF_CHANGE_FORBIDDEN", "Ви не можете змінювати власну роль або стан активності.", 403)
            if role != user.role or active != user.is_active:
                user.role, user.is_active = role, active
                revoke(user)
        return Response(UserSerializer(user).data)

class PlantsView(APIView):
    def get(self, request):
        plants = Plant.objects.filter(active=True)
        if request.query_params.get('analysis'):
            analysis = get_object_or_404(visible(request.user), pk=request.query_params['analysis'])
            plants = Plant.objects.filter(Q(active=True) | Q(pk=analysis.plant_id))
        return Response(PlantSerializer(plants.order_by("name"), many=True).data)

class AnalysesView(APIView):
    def get(self, request, plant_id=None):
        qs = visible(request.user)
        if plant_id:
            get_object_or_404(Plant, pk=plant_id)
            qs = qs.filter(plant_id=plant_id)
        # The creation CTA is scoped to this owner, independently of list filters.
        own_open = qs.filter(owner=request.user, collection_open=True).first() if plant_id else None
        if request.query_params.get("state"):
            qs = qs.filter(lifecycle_state=request.query_params["state"])
        if request.query_params.get("search"):
            qs = qs.filter(name__icontains=request.query_params["search"][:180])
        response = page(request, qs, AnalysisSerializer)
        response.data["open_analysis"] = AnalysisSerializer(own_open).data if own_open else None
        return response
    def post(self, request, plant_id):
        plant = get_object_or_404(Plant, pk=plant_id)
        if not plant.active:
            raise Problem("PLANT_INACTIVE", "Цю станцію архівовано. Перш ніж створити аналіз, виберіть активну станцію на сторінці огляду.", 409)
        data = checked(CreateAnalysisSerializer, request.data)
        ids = data["package_ids"]
        packages = list(plant.packages.filter(id__in=ids, active=True).order_by("code"))
        drone = plant.drones.filter(pk=data["drone_profile_id"], active=True).first()
        if len(packages) != len(ids):
            raise Problem("INVALID_CATALOG_SELECTION", "Недоступний застарілий профіль послуг.")
        if drone is None:
            raise Problem("INVALID_CATALOG_SELECTION", "Виберіть дрон, доступний для цієї станції.")
        with transaction.atomic():
            analysis = Analysis.objects.create(plant=plant, owner=request.user, updated_by=request.user,
                name=f"{plant.code}.{timezone.now():%Y%m%d.%H%M}.{uuid.uuid4().hex[:6]}", acquisition_date=data["acquisition_date"],
                package_snapshots=list(PackageSerializer(packages, many=True).data), drone_snapshot=dict(DroneSerializer(drone).data))
        response = dict(AnalysisSerializer(analysis).data)
        if data['auto_campaign']:
            from .campaigns import auto_campaign, campaign_data
            try:
                response['auto_campaign'] = campaign_data(auto_campaign(analysis, request.user))
            except Problem as exc:
                response['auto_campaign_error'] = f"{exc.detail['message']} Відкрийте розділ «Польоти», щоб перевірити ділянки польотів і типові налаштування профілю."
            except Exception:
                import logging
                logging.getLogger(__name__).exception('Initial automatic campaign failed for saved analysis %s', analysis.id)
                response['auto_campaign_error'] = 'Автоматичний розрахунок тимчасово недоступний. Аналіз збережено; відкрийте розділ «Польоти», щоб повторити спробу.'
        return Response(response, status=201)

class AnalysisView(APIView):
    def get(self, request, pk):
        return Response(AnalysisSerializer(get_object_or_404(visible(request.user), pk=pk)).data)
    def patch(self, request, pk):
        data = checked(UpdateAnalysisSerializer, request.data)
        with transaction.atomic():
            analysis = get_object_or_404(visible(request.user).select_for_update(), pk=pk)
            for key, value in data.items():
                setattr(analysis, key, value)
            analysis.updated_by = request.user
            analysis.save()
        return Response(AnalysisSerializer(analysis).data)

def health(request):
    return JsonResponse({"status": "ok"})

def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT PostGIS_Version()")
            cursor.fetchone()
            cursor.execute("SELECT 1 FROM core_user LIMIT 1")
        return JsonResponse({"status": "ready"})
    except Exception:
        return JsonResponse({"error": {"code": "NOT_READY", "message": "База даних недоступна або очікує оновлення структури.", "fields": {}}}, status=503)

def not_found(request, exception=None):
    return JsonResponse({"error": {"code": "NOT_FOUND", "message": "Не знайдено.", "fields": {}}}, status=404)
