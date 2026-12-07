"""Solar irradiance and weather windows in the station's time zone.

Daily forecasts use DNI, DHI and GHI. Monthly estimates use Haurwitz
clear-sky GHI, Erbs decomposition and isotropic transposition with albedo 0.2.
"""
import hashlib
import json
import math
from datetime import datetime, date, time, timedelta, timezone as utc_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import urlencode
from urllib.request import urlopen
import numpy as np
import pandas as pd
import pvlib
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from .api import Problem
from .models import Plant, PlantGeometryVersion, ForecastCache, User, Campaign
from .views import require_admin, visible

MODEL = {'version': 'poa-isotropic-haurwitz-erbs-v1', 'pvlib_version': pvlib.__version__,
         'solar_position': 'nrel_numpy; geometric zenith; pressure=0 (no refraction)',
         'transposition': 'isotropic', 'albedo': .2, 'monthly_clear_sky': 'haurwitz + erbs',
         'tracker': 'horizontal north-south axis; max_angle=30; backtrack=False',
         'terrain_shading': 'not modelled', 'threshold_poa_wm2': 600, 'threshold_cloud_percent_exclusive': 10}
VARIABLES = ['cloud_cover', 'shortwave_radiation_instant', 'diffuse_radiation_instant', 'direct_normal_irradiance_instant']
FRESH = timedelta(minutes=30)
STALE_LIMIT = timedelta(hours=24)


def mounting(value):
    keys = {'type', 'orientation', 'inclination_deg', 'fixed_direction', 'tracking_mode'}
    if not isinstance(value, dict) or set(value) - keys - {'timezone'} or not keys <= set(value):
        raise Problem('MOUNTING_REQUIRED', 'У налаштуваннях станції задайте тип кріплення, орієнтацію та нахил панелей.')
    tilt = value['inclination_deg']
    if (value['type'] not in ('fixed', 'tracked') or value['orientation'] not in ('south', 'east_west', 'north')
        or type(tilt) not in (int, float) or not math.isfinite(tilt) or not 0 <= tilt <= 90
        or value['fixed_direction'] not in ('east', 'west') or value['tracking_mode'] not in ('optimal', 'level')
        or (value['type'] == 'tracked' and value['orientation'] != 'east_west')):
        raise Problem('INVALID_MOUNTING', 'Виберіть коректні налаштування панелей; модулі зі стеженням використовують орієнтацію схід — захід.')
    return dict(value)


def geometry_coordinate(geometry):
    if not isinstance(geometry, dict):
        return None, None
    for takeoff in geometry.get('takeoffs', []):
        if isinstance(takeoff, dict) and takeoff.get('coordinate') is not None:
            return takeoff['coordinate'], 'takeoff'
    for area in geometry.get('flight_areas', []):
        if isinstance(area, dict) and area.get('purpose') == 'survey' and area.get('vertices'):
            return area['vertices'][0].get('coordinate'), 'flight_area'
    return None, None


def accessible_campaign_geometry(plant, user):
    # Read only: private campaign geometry must never become shared plant data.
    rows = Campaign.objects.filter(analysis__in=visible(user), analysis__plant=plant).order_by('-created_at', 'id')
    for value in rows.values_list('input_snapshot', flat=True)[:100]:
        geometry = value.get('geometry') if isinstance(value, dict) else None
        if geometry_coordinate(geometry)[0] is not None:
            return geometry
    return None


def station_zone(plant, required=True):
    try:
        ZoneInfo(plant.timezone)
        confirmed = plant.timezone != 'UTC' or (isinstance(plant.mounting_settings, dict) and plant.mounting_settings.get('timezone') == 'UTC')
    except (ValueError, ZoneInfoNotFoundError):
        confirmed = False
    if not confirmed and required:
        raise Problem('NO_TIMEZONE', 'Часовий пояс станції не налаштовано. Адміністратор може задати його в налаштуваннях.')
    # UTC is a labelled display fallback only, never an inferred station timezone.
    return plant.timezone if confirmed else 'UTC', confirmed


def location(plant, geometry=None, require_timezone=True):
    if plant.location:
        coord, source = list(plant.location.coords), 'plant_location'
    else:
        template = PlantGeometryVersion.objects.filter(plant=plant).order_by('-version').first()
        coord, kind = geometry_coordinate(template.geometry if template else None)
        source = 'plant_template_' + kind if kind else None
        if coord is None:
            coord, kind = geometry_coordinate(geometry)
            source = 'campaign_' + kind if kind else None
    if coord is None:
        raise Problem('NO_LOCATION', 'Розташування відсутнє. Збережіть ділянку польотів або точку зльоту в одній зі своїх кампаній.')
    if not isinstance(coord, (list, tuple)) or len(coord) != 2 or any(type(x) not in (int, float) or not math.isfinite(x) for x in coord) or not -180 <= coord[0] <= 180 or not -90 <= coord[1] <= 90:
        raise Problem('NO_LOCATION', 'Некоректне розташування станції.')
    station_zone(plant, required=require_timezone)
    return coord, source


def validate_provider(raw):
    """Reject units, missing/null/nonfinite values and nonhourly or unsorted data."""
    units, hourly = raw['hourly_units'], raw['hourly']
    if units.get('time') != 'unixtime' or units.get('cloud_cover') != '%' or any(units.get(k) != 'W/m²' for k in VARIABLES[1:]):
        raise ValueError('Unexpected weather units')
    stamps = hourly['time']
    if not isinstance(stamps, list) or not 24 <= len(stamps) <= 410:
        raise ValueError('Incomplete forecast')
    for i, stamp in enumerate(stamps):
        if type(stamp) not in (float, int) or not math.isfinite(stamp) or (i and stamp - stamps[i-1] != 3600):
            raise ValueError('Invalid forecast timestamps')
    for key in VARIABLES:
        values = hourly[key]
        limit = 100 if key == 'cloud_cover' else 1600
        if not isinstance(values, list) or len(values) != len(stamps) or any(type(v) not in (float, int) or not math.isfinite(v) or not 0 <= v <= limit for v in values):
            raise ValueError('Incomplete forecast values')
    return raw


def fetch_open_meteo(coordinate, tz):
    params = dict(longitude=coordinate[0], latitude=coordinate[1], hourly=','.join(VARIABLES),
                  forecast_days=16, timeformat='unixtime', timezone=tz)
    with urlopen('https://api.open-meteo.com/v1/forecast?' + urlencode(params), timeout=4) as response:
        payload = response.read(2_000_001)
    if len(payload) > 2_000_000:
        raise ValueError('Oversized forecast')
    return validate_provider(json.loads(payload))


def forecast(coordinate, tz, now):
    key = hashlib.sha256(json.dumps([coordinate, tz, now.astimezone(ZoneInfo(tz)).date().isoformat(), VARIABLES]).encode()).hexdigest()
    cached = ForecastCache.objects.filter(pk=key).first()
    if cached and timedelta(0) <= now - cached.fetched_at < FRESH:
        return cached.payload, cached.fetched_at, False, ''
    try:
        raw = fetch_open_meteo(coordinate, tz)
        ForecastCache.objects.update_or_create(key=key, defaults={'payload': raw, 'fetched_at': now})
        # Cache is replaceable provider data, never user records or campaign snapshots.
        ForecastCache.objects.filter(fetched_at__lt=now-STALE_LIMIT*2).delete()
        return raw, now, False, ''
    except Exception:
        if cached and timedelta(0) <= now - cached.fetched_at <= STALE_LIMIT:
            return cached.payload, cached.fetched_at, True, 'Сервіс погоди недоступний; показано застарілий прогноз. Оновіть його перед використанням погодних інтервалів.'
        raise Problem('WEATHER_UNAVAILABLE', 'Прогноз Open-Meteo недоступний. Спробуйте пізніше або задайте інтервали польотів вручну.', 503)


def poa(times, coordinate, settings, radiation=None):
    solar = pvlib.solarposition.get_solarposition(times, coordinate[1], coordinate[0], altitude=0, pressure=0, method='nrel_numpy')
    zenith, azimuth = solar.zenith, solar.azimuth
    if radiation is None:
        ghi = pvlib.clearsky.haurwitz(zenith)['ghi']
        split = pvlib.irradiance.erbs(ghi, zenith, times)
        dni, dhi = split.dni, split.dhi
    else:
        ghi, dhi, dni = (pd.Series(radiation[k], index=times) for k in VARIABLES[1:])
    if settings['type'] == 'tracked':
        if settings['tracking_mode'] == 'level':
            tilt, facing = 0, 180
        else:
            track = pvlib.tracking.singleaxis(zenith, azimuth, axis_tilt=0, axis_azimuth=0, max_angle=30, backtrack=False)
            tilt, facing = track.surface_tilt.fillna(0), track.surface_azimuth.fillna(180)
    else:
        tilt = settings['inclination_deg']
        facing = {'south': 180, 'north': 0}.get(settings['orientation'], 90 if settings['fixed_direction'] == 'east' else 270)
    result = pvlib.irradiance.get_total_irradiance(tilt, facing, zenith, azimuth, dni, ghi, dhi, albedo=.2, model='isotropic').poa_global
    return np.where(zenith < 90, np.maximum(0, result), 0).tolist()


def intervals(samples, use_clouds=True):
    """Intersect linear half-intervals; do not bridge missing data or local days.

    Cloud boundary is strict: the returned boundary instant at 10% is open.
    Campaign snapshots move such boundaries inward by one second.
    """
    found = []
    for a, b in zip(samples, samples[1:]):
        ta, tb = datetime.fromisoformat(a['time']), datetime.fromisoformat(b['time'])
        delta = tb.timestamp()-ta.timestamp()
        if not 0 < delta <= 3600 or a.get('poa_wm2') is None or b.get('poa_wm2') is None:
            continue
        lo, hi = 0., 1.
        valid = True
        for av, bv, threshold, strict in [(a['poa_wm2'], b['poa_wm2'], 600, False)] + ([(10-a['cloud_percent'], 10-b['cloud_percent'], 0, True)] if use_clouds else []):
            av, bv = av-threshold, bv-threshold
            if av == bv:
                if av < 0 or (strict and av == 0): valid = False
            elif bv > av:
                lo = max(lo, -av/(bv-av))
            else:
                hi = min(hi, -av/(bv-av))
        if not valid or lo >= hi:
            continue
        left, right = ta.timestamp()+max(0,lo)*delta, ta.timestamp()+min(1,hi)*delta
        if right <= left:
            continue
        if found and abs(found[-1][1]-left) < .001:
            # Do not merge across a strict cloud=10% boundary.
            if not use_clouds or a['cloud_percent'] < 10:
                found[-1][1] = right
                continue
        found.append([left, right])
    return found


def day_data(samples, tz, first, count, use_clouds=True):
    zone = ZoneInfo(tz)
    windows = intervals(samples, use_clouds)
    days = []
    for n in range(count):
        day = first + timedelta(days=n)
        left = datetime.combine(day, time(), zone).timestamp()
        right = datetime.combine(day+timedelta(days=1), time(), zone).timestamp()
        periods = []
        for a,b in windows:
            a,b = max(a,left),min(b,right)
            if b > a:
                periods.append({'starts_at':datetime.fromtimestamp(a,zone).isoformat(), 'ends_at':datetime.fromtimestamp(b,zone).isoformat(), 'duration_s':round(b-a)})
        curve = [s for s in samples if left <= datetime.fromisoformat(s['time']).timestamp() <= right]
        days.append({'date':day.isoformat(), 'samples':curve, 'windows':periods, 'state':'no_inputs' if len(curve)<2 else 'available' if periods else 'no_window'})
    return days


def planner(plant, mode='daily', now=None, geometry=None, allow_partial=False):
    now = now or timezone.now()
    if mode not in ('daily', 'monthly'):
        raise Problem('INVALID_MODE', 'Виберіть щоденний або місячний прогноз.')
    partial_allowed = allow_partial and mode == 'daily'
    coordinate, source = location(plant, geometry=geometry, require_timezone=not partial_allowed)
    tz, timezone_confirmed = station_zone(plant, required=not partial_allowed)
    try:
        settings = mounting(plant.mounting_settings)
    except Problem:
        if not partial_allowed: raise
        settings = None
    setup_required = settings is None or not timezone_confirmed
    today = now.astimezone(ZoneInfo(tz)).date()
    base = dict(mode=mode, timezone=tz, timezone_confirmed=timezone_confirmed, poa_available=settings is not None, location=coordinate, location_source=source, mounting=settings,
                mounting_version=plant.mounting_version, model=MODEL, units={'poa':'W/m²', 'cloud':'%'}, days=[])
    if mode == 'daily':
        raw, fetched, stale, message = forecast(coordinate, tz, now)
        try:
            validate_provider(raw)
            times = pd.to_datetime(raw['hourly']['time'], unit='s', utc=True).tz_convert(tz)
            values = poa(times, coordinate, settings, raw['hourly']) if settings is not None else [None] * len(times)
            samples = [{'time':t.isoformat(), 'poa_wm2':p, 'cloud_percent':c, **{label:raw['hourly'][key][i] for label,key in zip(('ghi_wm2','dhi_wm2','dni_wm2'),VARIABLES[1:])}} for i,(t,p,c) in enumerate(zip(times,values,raw['hourly']['cloud_cover']))]
            if times[0].date() > today or times[-1].date() < today:
                raise ValueError('Forecast outside horizon')
            days = day_data(samples,tz,today,16)
            if setup_required:
                for day in days:
                    day['windows'] = []
                    day['state'] = 'setup_required' if day['samples'] else 'no_inputs'
                missing = ('Кут і напрямок панелей' if settings is None else '') + (' та часовий пояс станції' if settings is None and not timezone_confirmed else 'Часовий пояс станції' if not timezone_confirmed else '')
                message = ' '.join(filter(None, [message, f'Прогноз хмарності доступний. {missing} потрібно налаштувати перед розрахунком інтервалів інспекції.']))
            return {**base, 'source':'Open-Meteo', 'fetched_at':fetched.isoformat(), 'stale':stale,
                    'state':'stale' if stale else 'setup_required' if setup_required else 'available', 'message':message, 'usable_for_campaign':not stale and not setup_required,
                    'horizon_start':times[0].isoformat(), 'horizon_end':times[-1].isoformat(),
                    'days':days}
        except (KeyError, ValueError, TypeError):
            raise Problem('WEATHER_UNAVAILABLE', 'Дані прогнозу неповні; задайте інтервали вручну або повторіть спробу.', 503)
    days = []
    month = today.month-1 + (1 if today.day > 15 else 0)
    for n in range(12):
        representative = date(today.year+(month+n)//12, (month+n)%12+1, 15)
        end = representative+timedelta(days=1)
        times = pd.date_range(str(representative), str(end), freq='15min', tz=tz)
        values = poa(times,coordinate,settings)
        samples = [{'time':t.isoformat(), 'poa_wm2':p, 'cloud_percent':None} for t,p in zip(times,values)]
        days += day_data(samples,tz,representative,1,False)
    return {**base, 'source':'pvlib clear-sky', 'fetched_at':None, 'computed_at':now.isoformat(), 'stale':False,
            'state':'available', 'usable_for_campaign':False, 'message':'Сезонна оцінка за ясного неба. Без прогнозу хмарності; не є прогнозом погоди для польотів.', 'days':days}


def campaign_weather(plant, start_date, now=None, geometry=None):
    now = now or timezone.now()
    result = planner(plant,'daily',now,geometry=geometry)
    today = now.astimezone(ZoneInfo(plant.timezone)).date()
    if not today <= start_date < today+timedelta(days=16):
        raise Problem('WEATHER_HORIZON', 'Дата початку поза межами прогнозу на 16 днів. Задайте інтервали вручну або виберіть дату в межах прогнозу.')
    if start_date > datetime.fromisoformat(result['horizon_end']).date():
        raise Problem('WEATHER_HORIZON', 'Для цієї дати початку немає даних прогнозу. Задайте інтервали вручну.')
    if not result['usable_for_campaign']:
        raise Problem('STALE_WEATHER', 'Оновіть застарілий прогноз або задайте інтервали вручну.')
    selected = []
    for day in result['days']:
        if day['date'] < start_date.isoformat():
            continue
        for w in day['windows']:
            # Strict clouds<10 and future-only windows; keep local DST offsets.
            a = max(datetime.fromisoformat(w['starts_at']), now)+timedelta(seconds=1)
            b = datetime.fromisoformat(w['ends_at'])-timedelta(seconds=1)
            if b > a:
                selected.append({'starts_at':a.astimezone(ZoneInfo(plant.timezone)).isoformat(), 'ends_at':b.isoformat()})
    if len(selected) > 100:
        raise Problem('TOO_MANY_WINDOWS', 'Прогноз містить понад 100 окремих інтервалів. Задайте меншу кількість інтервалів вручну.')
    if not selected:
        raise Problem('NO_WEATHER_WINDOW', 'Немає відповідного інтервалу за прогнозом. Задайте інтервали вручну або повторіть спробу після оновлення прогнозу.')
    return {**{k:v for k,v in result.items() if k not in ('days','message','state','usable_for_campaign')},
            'days':[d for d in result['days'] if d['date'] >= start_date.isoformat()], 'evaluated_at':now.isoformat(), 'windows':selected, 'policy':'weather_forecast_v1'}


class MountingView(APIView):
    def get(self, request, plant_id):
        plant = get_object_or_404(Plant,pk=plant_id)
        return Response({'settings':plant.mounting_settings, 'version':plant.mounting_version, 'timezone':plant.timezone})
    def put(self, request, plant_id):
        require_admin(request.user)
        if not isinstance(request.data,dict) or not {'settings','expected_version'} <= set(request.data) or set(request.data) - {'settings','expected_version','timezone'}:
            raise Problem('INVALID_INPUT','Потрібні налаштування панелей та очікувана версія.')
        settings = mounting(request.data['settings'])
        settings.pop('timezone', None)
        tz = request.data.get('timezone')
        if tz is not None:
            try:
                if not isinstance(tz, str): raise ValueError()
                ZoneInfo(tz)
            except (ValueError, ZoneInfoNotFoundError):
                raise Problem('INVALID_TIMEZONE', 'Введіть коректний часовий пояс станції у форматі IANA, наприклад Europe/Kyiv.')
            settings['timezone'] = tz
        with transaction.atomic():
            require_admin(User.objects.get(pk=request.user.pk))
            plant = get_object_or_404(Plant.objects.select_for_update(),pk=plant_id)
            if type(request.data['expected_version']) is not int or request.data['expected_version'] != plant.mounting_version:
                raise Problem('STALE_VERSION','Налаштування панелей змінено. Відкрийте редактор повторно перед збереженням.',409)
            if tz is not None: plant.timezone = tz
            elif isinstance(plant.mounting_settings, dict) and plant.mounting_settings.get('timezone') == plant.timezone: settings['timezone'] = plant.timezone
            plant.mounting_settings=settings
            plant.mounting_version+=1
            plant.save(update_fields=['mounting_settings','mounting_version','timezone'])
        return Response({'settings':settings,'version':plant.mounting_version,'timezone':plant.timezone})


class FlightTimePlannerView(APIView):
    def get(self, request, plant_id):
        plant = get_object_or_404(Plant,pk=plant_id)
        return Response(planner(plant,request.query_params.get('mode','daily'), geometry=accessible_campaign_geometry(plant, request.user), allow_partial=True))
