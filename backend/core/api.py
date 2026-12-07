from datetime import timedelta
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sessions.models import Session
from django.db import connection, transaction
from django.http import JsonResponse
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import APIException, AuthenticationFailed
from .models import AuthAttempt

class Problem(APIException):
    def __init__(self, code, message, status=422, fields=None):
        self.status_code = status
        self.detail = {"code": code, "message": message, "fields": fields or {}}

def exception_handler(exc, context):
    from rest_framework.views import exception_handler as drf_handler
    response = drf_handler(exc, context)
    if response is None:
        import logging
        logging.getLogger(__name__).exception("API failure")
        from rest_framework.response import Response
        return Response({"error": {"code": "INTERNAL_ERROR", "message": "Сервіс недоступний.", "fields": {}}}, status=500)
    if isinstance(exc, Problem):
        response.data = {"error": exc.detail}
    else:
        code = {400: "VALIDATION_ERROR", 401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND", 429: "RATE_LIMITED"}.get(response.status_code, "REQUEST_FAILED")
        message = str(response.data.get("detail", "Перевірте заповнені поля."))
        if response.status_code == 404:
            message = "Не знайдено."
        elif message.startswith("CSRF Failed:"):
            message = "Не вдалося перевірити захист запиту. Оновіть сторінку та спробуйте ще раз."
        response.data = {"error": {"code": code, "message": message, "fields": response.data if isinstance(response.data, dict) and "detail" not in response.data else {}}}
    return response

def csrf_failure(request, reason=""):
    return JsonResponse({"error": {"code": "CSRF_FAILED", "message": "Оновіть сторінку та спробуйте ще раз.", "fields": {}}}, status=403)

class SessionAuth(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"
    def authenticate(self, request):
        user = request._request.user
        if user.is_authenticated and request.session.get("auth_version") != user.auth_version:
            logout(request._request)
            raise AuthenticationFailed("Сеанс скасовано. Увійдіть знову.")
        return super().authenticate(request)

class FullSession(BasePermission):
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        if request.user.must_change_password:
            raise Problem("PASSWORD_CHANGE_REQUIRED", "Змініть пароль, щоб продовжити.", 403)
        return True

class Pagination(PageNumberPagination):
    page_size_query_param = "page_size"
    max_page_size = 100

def admin_lock():
    # One lock for ALL role/active changes including bootstrap/recovery.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(72104101)")

def revoke(user):
    user.auth_version += 1
    user.save()
    Session.objects.filter(usersession__user=user).delete()

def limit_auth(request):
    if not isinstance(request.data, dict):
        raise Problem("BAD_REQUEST", "Очікується об’єкт JSON.", 400)
    email = str(request.data.get("email", "")).strip().lower()[:254]
    ip = request.META.get("HTTP_X_REAL_IP", request.META.get("REMOTE_ADDR", "unknown")) if settings.TRUST_PROXY else request.META.get("REMOTE_ADDR", "unknown")
    denied = False
    with transaction.atomic():
        for key, maximum in [("ip:" + ip, 30), ("email:" + email, 10)]:
            AuthAttempt.objects.get_or_create(key=key, defaults={"started_at": timezone.now()})
            row = AuthAttempt.objects.select_for_update().get(pk=key)
            if row.started_at < timezone.now() - timedelta(minutes=15):
                row.count, row.started_at = 0, timezone.now()
            row.count += 1
            row.save()
            denied |= row.count > maximum
    if denied:
        raise Problem("RATE_LIMITED", "Забагато спроб. Спробуйте через 15 хвилин.", 429)
