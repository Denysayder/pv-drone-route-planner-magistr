"""Campaign HTTP services; all ownership is inherited from the analysis."""
import hashlib
import json
import uuid
from datetime import date
from django.contrib.gis.geos import Polygon, Point
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from .api import Problem
from .localization import normalize_assumption
from .models import (Plant, User, Campaign, CampaignInputVersion, PlantGeometryVersion,
                     FlightArea, ExclusionZone, EvaluationBatch, Takeoff, Job)
from .views import visible, require_admin
from .geometry import validate_geometry, empty_geometry, identifier


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def owned(request, analysis_id):
    return get_object_or_404(visible(request.user), pk=analysis_id)


def job_data(job):
    from .localization import job_message
    return {"id": str(job.id), "state": job.state, "input_version": job.input_version,
            "attempts": job.attempts, "error_code": job.error_code, "error_message": job_message(job.error_message), "updated_at": job.updated_at}


def campaign_data(c):
    from .exports import dji_capability, qgroundcontrol_capability
    return {"id": str(c.id), "analysis_id": str(c.analysis_id), "name": c.name,
            "start_date": c.start_date, "timezone": c.timezone, "revision": c.revision,
            "status": c.status, "input_hash": c.input_hash, "input_snapshot": c.input_snapshot,
            "created_by": c.created_by.name, "created_at": c.created_at,
            "job": job_data(c.jobs.get(input_version=c.revision)), "planner_available": True, "selected": c.selected,
            "result": result_data(c), "export_capabilities": {'dji_wpml': dji_capability(c.input_snapshot),
                                                              'qgroundcontrol_plan': qgroundcontrol_capability()}}


def result_data(c):
    result = c.results.filter(revision=c.revision).first()
    if result is None: return None
    snapshot = result.snapshot.copy()
    if 'assumptions' in snapshot:
        snapshot['assumptions'] = [normalize_assumption(value) for value in snapshot['assumptions']]
    snapshot['deleted_route_ids'] = [
        str(route_id) for route_id in result.routes.filter(deleted_at__isnull=False).values_list('id', flat=True)
    ]
    return snapshot


def snapshot(analysis, data):
    if not isinstance(data, dict) or set(data) - {"name", "start_date", "geometry", "template_version", "battery_hotswap", "expected_revision", "drone_profile_id", "package_ids", "manual_windows", "flight_settings", "window_policy"}:
        raise Problem("INVALID_INPUT", "Неприпустимі властивості, батьківський об’єкт або автор польотної кампанії.")
    name = data.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 180:
        raise Problem("INVALID_NAME", "Введіть назву польотної кампанії (1–180 символів).")
    try:
        start = date.fromisoformat(data.get("start_date", ""))
    except (ValueError, TypeError):
        raise Problem("INVALID_DATE", "Використовуйте формат РРРР-ММ-ДД.")
    geometry, metrics = validate_geometry(data.get("geometry"))
    if not geometry["takeoffs"]:
        raise Problem("TAKEOFF_REQUIRED", "Перед збереженням польотної кампанії додайте хоча б одну точку зльоту.", fields={"geometry.takeoffs": "Обов’язкове поле"})
    missing = [a["id"] for a in geometry["flight_areas"] if a["purpose"] == "survey" and not a.get("selected_edge")]
    if missing:
        raise Problem("DIRECTION_REQUIRED", "Виберіть ребро напрямку польоту для кожної ділянки знімання.", fields={area_id: "Потрібно вибрати ребро напрямку польоту" for area_id in missing})
    from .serializers import DroneSerializer, PackageSerializer
    profile = analysis.drone_snapshot
    packages = analysis.package_snapshots
    from .drone_catalog import real_profile, flight_settings
    if 'drone_profile_id' not in data:
        current = analysis.plant.drones.filter(pk=profile.get('id'), active=True, planning_enabled=True).first()
        current = current or (real_profile(analysis.plant) if not profile.get('planning_enabled') else None)
        if current:
            profile = dict(DroneSerializer(current).data)
    if "drone_profile_id" in data:
        drone_id = identifier(data["drone_profile_id"])
        drone = analysis.plant.drones.filter(pk=drone_id, active=True).first()
        if drone is None:
            raise Problem("INVALID_CATALOG_SELECTION", "Виберіть дрон, доступний для цієї станції.")
        profile = dict(DroneSerializer(drone).data)
    if "package_ids" in data:
        ids = data["package_ids"]
        if not isinstance(ids, list) or len(ids) > 100:
            raise Problem("INVALID_CATALOG_SELECTION", "Некоректний список застарілих профілів послуг.")
        ids = [identifier(value) for value in ids]
        rows = list(analysis.plant.packages.filter(pk__in=ids, active=True).order_by("code"))
        if len(rows) != len(ids):
            raise Problem("INVALID_CATALOG_SELECTION", "Виберіть пакети послуг, доступні для цієї станції.")
        packages = list(PackageSerializer(rows, many=True).data)
    if not isinstance(profile, dict) or not profile.get("id") or type(profile.get("version")) is not int:
        raise Problem("PROFILE_REQUIRED", "Аналіз не має коректного профілю дрона із зазначеною версією.", fields={"drone_profile": "Обов’язкове поле"})
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo(analysis.plant.timezone)
    except (ValueError, ZoneInfoNotFoundError):
        raise Problem("INVALID_TIMEZONE", "Для станції потрібно вказати часовий пояс IANA.")
    version = data.get("template_version")
    if type(version) is not int or version < 0 or (version and not PlantGeometryVersion.objects.filter(plant=analysis.plant, version=version).exists()):
        raise Problem("INVALID_TEMPLATE", "Версія шаблону має належати цій станції.")
    if type(data.get("battery_hotswap", True)) is not bool:
        raise Problem("INVALID_INPUT", "Параметр заміни акумуляторів має бути логічним значенням.")
    from .solver import DEFAULT_POLICY, VERSION, windows, DomainError
    training = any(p.get('requirements', {}).get('terrain') == 'flat_assumption' for p in packages)
    settings = flight_settings(profile.get('camera'), data.get('flight_settings'))
    policy = dict(DEFAULT_POLICY) if training or settings else None
    window_policy = data.get('window_policy', 'manual')
    if window_policy not in ('manual', 'weather_forecast_v1'):
        raise Problem('INVALID_WINDOW_POLICY', 'Виберіть ручні інтервали або інтервали щоденного прогнозу.')
    if window_policy == 'weather_forecast_v1' and 'manual_windows' in data:
        raise Problem('INVALID_WINDOW_POLICY', 'Виберіть лише один тип інтервалів: ручні або за прогнозом погоди.')
    weather = None
    if window_policy == 'weather_forecast_v1':
        from .weather import campaign_weather
        weather = campaign_weather(analysis.plant, start, geometry=geometry)
    window_input = {"timezone": analysis.plant.timezone, "start_date": start.isoformat(), "planning_policy": policy}
    if 'manual_windows' in data:
        from .window_times import manual_window_times
        window_input['manual_windows'] = manual_window_times(data['manual_windows'], analysis.plant.timezone)
        try: windows(window_input)
        except DomainError as e: raise Problem(e.code, e.message)
    return {**({"window_policy": window_policy, "weather_snapshot": weather} if weather else {}), "schema_version": 2, "algorithm_version": VERSION, "planning_policy": policy,
            **({'flight_settings': settings} if settings else {}),
            **({'manual_windows': window_input['manual_windows']} if 'manual_windows' in data else {}), "name": name.strip(), "start_date": start.isoformat(),
            "timezone": analysis.plant.timezone, "plant_id": str(analysis.plant_id),
            "plant_location": list(analysis.plant.location.coords) if analysis.plant.location else None,
            "provenance": analysis.plant.provenance, "analysis_id": str(analysis.id), "template_version": version, "geometry": geometry,
            "metrics": metrics, "battery_hotswap": data.get("battery_hotswap", True),
            "profiles": {"drone": profile, "packages": packages}}


def persist_geometry(c):
    FlightArea.objects.filter(campaign=c).delete()
    ExclusionZone.objects.filter(campaign=c).delete()
    Takeoff.objects.filter(campaign=c).delete()
    EvaluationBatch.objects.filter(campaign=c).delete()
    g = c.input_snapshot["geometry"]
    batches = {x["id"]: EvaluationBatch.objects.create(campaign=c, local_id=x["id"], name=x["name"]) for x in g["evaluation_batches"]}
    for key, model in [("flight_areas", FlightArea), ("exclusion_zones", ExclusionZone)]:
        for x in g[key]:
            coords = [v["coordinate"] for v in x["vertices"]]
            fields = dict(campaign=c, local_id=x["id"], name=x["name"], polygon=Polygon(coords + [coords[0]], *[ring+[ring[0]] for ring in x.get("holes",[])], srid=4326))
            if key == "flight_areas":
                fields.update(vertices=x["vertices"], selected_edge=x.get("selected_edge"), purpose=x["purpose"], evaluation_batch=batches.get(x.get("eb_id")), profile_reference=c.input_snapshot["profiles"]["drone"])
            model.objects.create(**fields)
    for x in g["takeoffs"]:
        Takeoff.objects.create(campaign=c, local_id=x["id"], name=x["name"], point=Point(*x["coordinate"], srid=4326))
    CampaignInputVersion.objects.create(campaign=c, revision=c.revision, snapshot=c.input_snapshot, input_hash=c.input_hash)
    job = Job.objects.create(campaign=c, input_version=c.revision, input_hash=c.input_hash)
    from .planning import enqueue_after_commit
    transaction.on_commit(lambda: enqueue_after_commit(str(job.id)), robust=True)


def auto_campaign(analysis, actor):
    """A repeatable initial auto action; Analysis creation itself retains its old API."""
    from .models import Analysis
    from .solver import windows, DomainError
    key = uuid.uuid5(analysis.id, 'initial-auto-campaign')
    with transaction.atomic():
        # Match manual creation's actor-first lock order before the parent lock.
        User.objects.select_for_update().get(pk=actor.pk)
        Analysis.objects.select_for_update().get(pk=analysis.pk)
        old = Campaign.objects.filter(analysis=analysis, idempotency_key=key).first()
        if old:
            return old
        template = PlantGeometryVersion.objects.filter(plant=analysis.plant).order_by('-version').first()
        if template is None:
            raise Problem('AUTO_CAMPAIGN_NOT_CONFIGURED', 'Станція не має підготовлених ділянок польотів.')
        value = snapshot(analysis, dict(name='Польотна кампанія 1', start_date=str(analysis.acquisition_date),
            geometry=template.geometry, template_version=template.version, battery_hotswap=True))
        drone = value['profiles']['drone']
        if not drone.get('planning_enabled') or not drone.get('camera') or value['planning_policy'] is None:
            raise Problem('PROFILE_REQUIRED', 'Виберіть дрон із налаштованою камерою та типовими параметрами знімання.')
        try:
            windows(value)
        except DomainError as exc:
            raise Problem(exc.code, exc.message)
        campaign = Campaign.objects.create(analysis=analysis, name=value['name'], start_date=value['start_date'],
            timezone=value['timezone'], status='PENDING', input_snapshot=value, input_hash=digest(value),
            created_by=actor, idempotency_key=key, request_hash=digest(value))
        persist_geometry(campaign)
        return campaign


class AutoCampaignView(APIView):
    def post(self, request, analysis_id):
        analysis = owned(request, analysis_id)
        if request.data:
            raise Problem('INVALID_INPUT', 'Автоматична польотна кампанія використовує збережені типові налаштування аналізу.')
        return Response(campaign_data(auto_campaign(analysis, request.user)))


class TemplateView(APIView):
    def get(self, request, plant_id):
        plant = get_object_or_404(Plant, pk=plant_id)
        latest = PlantGeometryVersion.objects.filter(plant=plant).order_by("-version").first()
        previous = None
        if request.query_params.get('analysis'):
            analysis = get_object_or_404(visible(request.user), pk=request.query_params['analysis'], plant=plant)
            if not latest:
                previous = Campaign.objects.filter(analysis=analysis, status='READY').first()
        geometry = latest.geometry if latest else previous.input_snapshot['geometry'] if previous else empty_geometry()
        return Response({"version": latest.version if latest else 0, "geometry": geometry,
                         "source": 'plant_template' if latest else 'last_campaign' if previous else 'empty',
                         "campaign_name": previous.name if previous else None,
                         "timezone": plant.timezone, "provenance": plant.provenance,
                         "center": list(plant.location.coords) if plant.location else None})
    def put(self, request, plant_id):
        require_admin(request.user)
        if not isinstance(request.data, dict) or set(request.data) != {"expected_version", "geometry"}:
            raise Problem("INVALID_INPUT", "Потрібні геометрія та очікувана версія.")
        geometry, metrics = validate_geometry(request.data["geometry"])
        with transaction.atomic():
            plant = get_object_or_404(Plant.objects.select_for_update(), pk=plant_id)
            require_admin(User.objects.get(pk=request.user.pk))
            latest = PlantGeometryVersion.objects.filter(plant=plant).order_by("-version").first()
            version = latest.version if latest else 0
            if type(request.data["expected_version"]) is not int or request.data["expected_version"] != version:
                raise Problem("STALE_VERSION", "Шаблон станції змінено. Оновіть сторінку перед збереженням.", 409)
            PlantGeometryVersion.objects.create(plant=plant, version=version+1, geometry=geometry, creator=request.user)
        return Response({"version": version+1, "geometry": geometry, "metrics": metrics})


class GeometryValidationView(APIView):
    def post(self, request):
        geometry, metrics = validate_geometry(request.data, require_area=False)
        return Response({"geometry": geometry, "metrics": metrics})


class CampaignsView(APIView):
    def get(self, request, analysis_id):
        analysis = owned(request, analysis_id)
        from .api import Pagination
        paginator = Pagination()
        rows = paginator.paginate_queryset(Campaign.objects.filter(analysis=analysis).select_related("created_by"), request)
        return paginator.get_paginated_response([campaign_data(c) for c in rows])
    def post(self, request, analysis_id):
        analysis = owned(request, analysis_id)
        key = identifier(request.headers.get("Idempotency-Key"))
        request_hash = digest({"analysis_id": str(analysis_id), "body": request.data})
        with transaction.atomic():
            # Serializes same user's submissions including cross-analysis key reuse.
            User.objects.select_for_update().get(pk=request.user.pk)
            old = Campaign.objects.filter(created_by=request.user, idempotency_key=key).first()
            if old:
                if old.request_hash != request_hash: raise Problem("IDEMPOTENCY_CONFLICT", "Цей ключ уже використано для інших вхідних даних.", 409)
                return Response(campaign_data(old))
            value = snapshot(analysis, request.data)
            c = Campaign.objects.create(analysis=analysis, name=value["name"], start_date=value["start_date"], timezone=value["timezone"],
                input_snapshot=value, input_hash=digest(value), status="PENDING", created_by=request.user, idempotency_key=key, request_hash=request_hash)
            persist_geometry(c)
        return Response(campaign_data(c), status=201)


class CampaignView(APIView):
    def get(self, request, analysis_id, pk):
        analysis = owned(request, analysis_id)
        return Response(campaign_data(get_object_or_404(Campaign, analysis=analysis, pk=pk)))
    def put(self, request, analysis_id, pk):
        analysis = owned(request, analysis_id)
        value = snapshot(analysis, request.data)
        with transaction.atomic():
            c = get_object_or_404(Campaign.objects.select_for_update(), analysis=analysis, pk=pk)
            if type(request.data.get("expected_revision")) is not int or request.data["expected_revision"] != c.revision:
                raise Problem("STALE_REVISION", "Польотну кампанію змінено. Оновіть сторінку перед збереженням.", 409)
            c.revision += 1
            c.name, c.start_date = value["name"], value["start_date"]
            c.input_snapshot, c.input_hash = value, digest(value)
            c.status = "PENDING"
            c.selected = False
            c.save()
            persist_geometry(c)
        return Response(campaign_data(c))


class JobView(APIView):
    def get(self, request, pk):
        job = get_object_or_404(Job.objects.filter(campaign__analysis__in=visible(request.user)), pk=pk)
        return Response(job_data(job))

class CampaignOperationView(APIView):
    def post(self, request, analysis_id, pk, operation):
        from .models import Analysis
        analysis = owned(request, analysis_id)
        with transaction.atomic():
            Analysis.objects.select_for_update().get(pk=analysis.pk)
            c = get_object_or_404(Campaign.objects.select_for_update(), analysis=analysis, pk=pk)
            if request.data.get('expected_revision') != c.revision:
                raise Problem('STALE_REVISION', 'Перед цією дією оновіть польотну кампанію.', 409)
            if operation == 'select':
                if c.status != 'READY': raise Problem('NOT_READY','Виберіть повністю розраховану польотну кампанію.')
                Campaign.objects.filter(analysis=analysis, selected=True).update(selected=False)
                c.selected=True;c.save(update_fields=['selected'])
            elif operation == 'retry':
                job=c.jobs.select_for_update().get(input_version=c.revision)
                if job.state in ('BLOCKED','FAILED'):
                    job.state='PENDING_DISPATCH';job.lease_until=None;job.error_code='';job.error_message='';job.save()
                    c.status='PENDING';c.save(update_fields=['status'])
                    from .planning import enqueue_after_commit
                    transaction.on_commit(lambda:enqueue_after_commit(str(job.id)), robust=True)
            else: raise Problem('INVALID_OPERATION','Невідома дія з польотною кампанією.',404)
        return Response(campaign_data(c))

class RouteView(APIView):
    def delete(self, request, analysis_id, pk, route_id):
        from .models import Analysis, Route
        from django.utils import timezone
        analysis=owned(request,analysis_id)
        with transaction.atomic():
            Analysis.objects.select_for_update().get(pk=analysis.pk)
            c=get_object_or_404(Campaign.objects.select_for_update(),analysis=analysis,pk=pk)
            if request.data.get('expected_revision') != c.revision: raise Problem('STALE_REVISION','Оновіть сторінку перед видаленням.',409)
            route=get_object_or_404(Route,result__campaign=c,result__revision=c.revision,pk=route_id)
            if route.deleted_at is None:
                route.deleted_at=timezone.now();route.save(update_fields=['deleted_at'])
            c.status='INVALIDATED';c.selected=False;c.save(update_fields=['status','selected'])
        return Response(campaign_data(c))

def route_source(route):
    result = route.result
    source = get_object_or_404(CampaignInputVersion, campaign_id=result.campaign_id, revision=result.revision)
    if source.input_hash != result.input_hash:
        raise Problem('ROUTE_INPUT_MISMATCH', 'Вхідний знімок не відповідає збереженому результату.', 409)
    return source


class ExportView(APIView):
    def get(self,request,analysis_id,pk,revision,route_id):
        from .models import Route
        from django.http import JsonResponse
        analysis=owned(request,analysis_id)
        route=get_object_or_404(Route,result__campaign__analysis=analysis,result__campaign_id=pk,result__revision=revision,pk=route_id,deleted_at__isnull=True)
        result=route.result
        from .exports import UNITS, dji_capability, qgroundcontrol_capability
        source = route_source(route).snapshot
        export_format = request.query_params.get('export_format', 'json')
        if export_format == 'dji_wpml':
            capability = dji_capability(source)
            raise Problem(capability['reason_code'], capability['reason'], 422)
        if export_format == 'qgroundcontrol_plan':
            capability = qgroundcontrol_capability()
            raise Problem(capability['reason_code'], capability['reason'], 422)
        if export_format != 'json':
            raise Problem('UNSUPPORTED_EXPORT', 'Виберіть JSON або інший доступний формат експорту.', 422)
        response=JsonResponse({'schema':'diploma.route','schema_version':1,'campaign_id':str(pk),'revision':revision,'input_hash':result.input_hash,
            'units': UNITS, 'coordinate_reference': {'crs': 'EPSG:4326', 'axis_order': ['longitude', 'latitude']},
            'height_reference': {'datum': 'AGL', 'ground_model': 'flat_ground_at_takeoff', 'amsl_known': False, 'ellipsoid_height_known': False},
            'timezone': source['timezone'],
            'planner_version':result.snapshot['planner_version'],'execution_readiness':result.snapshot['execution_readiness'],
            'assumptions': [normalize_assumption(value) for value in result.snapshot['assumptions']],
            'unresolved_parameters':result.snapshot['unresolved_parameters'],
            'route':route.snapshot,'windows':result.snapshot['windows']},json_dumps_params={'indent':2})
        response['Content-Disposition']=f'attachment; filename="route-{route_id}-r{revision}.json"'
        return response

class RouteSimulationView(APIView):
    def post(self, request, analysis_id, pk, revision, route_id):
        from .models import Route
        from .simulation.kinematic import Conditions, simulate
        from .simulation.mission import SimulationInputError, convert

        analysis = owned(request, analysis_id)
        route = get_object_or_404(
            Route.objects.select_related('result'), pk=route_id, deleted_at__isnull=True,
            result__campaign__analysis=analysis, result__campaign_id=pk, result__revision=revision,
        )
        source = route_source(route)
        if not isinstance(request.data, dict) or set(request.data) - set(Conditions.__dataclass_fields__):
            raise Problem('INVALID_SIMULATION_OPTIONS', 'Невідомі параметри симуляції.', 422)
        try:
            conditions = Conditions(**request.data)
            saved = route.result.snapshot
            next_start = next((r['starts_at'] for r in saved['routes']
                               if r['sequence'] == route.snapshot['sequence'] + 1), None)
            mission = convert(source.snapshot, route.snapshot, saved['windows'], next_start)
            report = simulate(mission, conditions)
        except SimulationInputError as error:
            raise Problem('SIMULATION_INPUT', str(error), 422) from error
        return Response({**report, 'campaign_id': str(pk), 'revision': revision, 'input_hash': source.input_hash})

class PrintView(APIView):
    def get(self,request,analysis_id,pk,revision):
        from .models import CampaignResult
        from django.http import HttpResponse
        from django.utils.html import escape
        from zoneinfo import ZoneInfo
        from datetime import datetime
        import math
        from .localization import assumption_label, display_name, window_source_label
        analysis=owned(request,analysis_id)
        result=get_object_or_404(CampaignResult,campaign__analysis=analysis,campaign_id=pk,revision=revision)
        source=CampaignInputVersion.objects.get(campaign_id=pk,revision=revision).snapshot
        tz=ZoneInfo(source['timezone'])
        def stamp(s):return escape(datetime.fromisoformat(s).astimezone(tz).strftime('%Y-%m-%d %H:%M %Z'))
        label='Планова оцінка' if source.get('flight_settings') else 'Лише навчальний перегляд'
        content=f'<h1>{escape(display_name(source["name"]))}</h1><p>{label} · {("Лише попередній перегляд" if result.snapshot["execution_readiness"] == "preview_only" else "Доступний експорт")} · Редакція {revision} · {escape(result.snapshot["planner_version"])}</p><p class="hash">{escape(result.input_hash)}</p>'
        content+=f'<p>Часовий пояс станції: {escape(source["timezone"])}. Координати: WGS84 / EPSG:4326 (довгота, широта). Висота: метри над землею, рівна поверхня на висоті точки зльоту; абсолютна й еліпсоїдальна висоти невідомі. Відстані враховують набір висоти та зниження. Реальний політ і сумісність із контролерами не перевірено.</p>'
        deleted=set(str(x) for x in result.routes.filter(deleted_at__isnull=False).values_list('id',flat=True))
        if deleted:content+='<p>ПОТРІБЕН ПЕРЕРАХУНОК — один або кілька маршрутів видалено.</p>'
        for w in result.snapshot['windows']:
            routes=[r for r in result.snapshot['routes'] if r['window_id']==w['id']]
            if not routes:continue
            content+=f'<h2>{escape(w["local_date"])}</h2><p>Інтервал: {stamp(w["starts_at"])} – {stamp(w["ends_at"])} ({escape(window_source_label(w["source"]))})</p>'
            content+='<table><thead><tr><th>Час початку</th><th>Ділянка станції</th><th>Тривалість</th><th>Акумулятори</th><th>Відстань</th><th>Висота над землею</th></tr></thead><tbody>'
            for r in routes:
                duration='—' if r['duration_s'] is None else f'{r["duration_s"]/60:.1f} хв'
                battery='—' if r['battery_estimate'] is None else str(r['battery_estimate'])+'x'
                content+=f'<tr><td>{stamp(r["starts_at"])}</td><td>{escape(display_name(r["name"]))}'+(' (видалено)' if r['id'] in deleted else '')+f'</td><td>{duration}</td><td>{battery}</td><td>{r["distance_m"]/1000:.2f} км</td><td>{r["nominal_agl_m"]} м</td></tr>'
            content+='</tbody></table>'
            for r in routes:
                coords=[v['coordinate'] for v in r['waypoints']];factor=math.cos(math.radians(coords[0][1]));xs=[c[0]*factor for c in coords];ys=[c[1] for c in coords];scale=min(700/max(max(xs)-min(xs),1e-10),420/max(max(ys)-min(ys),1e-10))
                points=' '.join(f'{20+(x-min(xs))*scale:.2f},{440-(y-min(ys))*scale:.2f}' for x,y in zip(xs,ys))
                content+=f'<section class="route-map"><h3>{escape(display_name(r["name"]))} · {escape(r["id"])}</h3><svg viewBox="0 0 740 460" role="img" aria-label="Збережений маршрут"><rect width="740" height="460" fill="#f1f5f8"/>'
                def ring_points(ring):
                    return ' '.join(f'{20+(c[0]*factor-min(xs))*scale:.2f},{440-(c[1]-min(ys))*scale:.2f}' for c in ring)
                area=next(a for a in source['geometry']['flight_areas'] if a['id']==r['area_id'])
                content+=f'<polygon points="{ring_points([v["coordinate"] for v in area["vertices"]])}" fill="#1477ce" fill-opacity=".1" stroke="#1477ce"/>'
                for ring in area.get('holes',[]):
                    content+=f'<polygon points="{ring_points(ring)}" fill="#f1f5f8" stroke="#e63d45"/>'
                for zone in source['geometry']['exclusion_zones']:
                    content+=f'<polygon points="{ring_points([v["coordinate"] for v in zone["vertices"]])}" fill="#e63d45" fill-opacity=".3" stroke="#e63d45"/>'
                content+=f'<polyline points="{points}" fill="none" stroke="#8c8500" stroke-width="2"/>'
                for q,(x,y) in enumerate(zip(xs,ys),1):content+=f'<circle cx="{20+(x-min(xs))*scale:.2f}" cy="{440-(y-min(ys))*scale:.2f}" r="3" fill="#0719bd"/>'
                content+='<text x="710" y="25" font-size="18">Пн ↑</text></svg><p>Синім: знімання · Червоним: заборонені зони / отвори · Жовтим: збережений повний маршрут. Географічний векторний перегляд без рельєфу та базової карти.</p></section>'
        content+='<h2>Припущення</h2><ul>'+''.join(f'<li>{escape(assumption_label(a))}</li>' for a in result.snapshot['assumptions'])+'</ul>'
        html='<!doctype html><html lang="uk"><meta charset="utf-8"><title>Знімок польотної кампанії</title><style>@page{size:A4;margin:14mm}body{font:12px Arial;margin:32px;color:#222}table{border-collapse:collapse;width:100%;table-layout:fixed}th,td{border:1px solid #bbb;padding:7px;text-align:left;overflow-wrap:anywhere}thead{display:table-header-group}tr,.route-map{break-inside:avoid}.hash{overflow-wrap:anywhere}h2,h3{break-after:avoid}svg{width:100%;max-height:420px}button{padding:10px}@media print{button{display:none}body{margin:0}}</style><button onclick="window.print()">Друк польотної кампанії</button>'+content+'</html>'
        return HttpResponse(html,content_type='text/html')
