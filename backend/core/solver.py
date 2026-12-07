"""Deterministic route planning over flat ground with stop-and-turn motion."""
import math
import time
import uuid
from datetime import datetime, date, time as daytime, timedelta, timezone
from zoneinfo import ZoneInfo
from dataclasses import dataclass, replace
from functools import cache
from pyproj import Geod
from shapely.geometry import Point, LineString, box
from shapely.ops import unary_union, nearest_points
from shapely.affinity import rotate
from .planner_contract import PlannerInput, PlannerResult, PlannedRoute, PlannedWaypoint, PlannedWindow
from .api import Problem
from .geometry import validate_geometry

from .navigation import Navigator
from .mission_space import mission_space
from .motion import NOMINAL_YAW_RATE_DPS, rest_to_rest_time
from .planning_methods import DomainError, PlanningMethods, boustrophedon_cells, fail, schedule_areas, sortie_breaks

LEGACY_VERSION = 'pv-stop-hover-1.6'
PREVIOUS_VERSION = 'pv-stop-hover-1.7'
VERSION = 'pv-stop-hover-1.8'
SUPPORTED_VERSIONS = (LEGACY_VERSION, PREVIOUS_VERSION, VERSION)
DEFAULT_POLICY = dict(version=1, terrain='flat_ground_preview', transit_buffer_m=50.0,
    nofly_buffer_m=3.0, clearance_m=0.05, acceleration_mps2=2.0, yaw_pause_s=2.0,
    climb_mps=2.0, descent_mps=1.5, land_s=10.0, hot_swap_s=60.0, cold_swap_s=180.0,
    window_start='09:00', window_end='17:00', window_days=14, coverage_tolerance=0.005)

def windows(snapshot):
    tz = ZoneInfo(snapshot['timezone'])
    weather = snapshot.get('window_policy') == 'weather_forecast_v1'
    supplied = snapshot.get('weather_snapshot', {}).get('windows') if weather else snapshot.get('manual_windows')
    result = []
    if 'manual_windows' in snapshot or weather:
        if not isinstance(supplied, list) or not 1 <= len(supplied) <= 100:
            fail('INVALID_WINDOW', 'Задайте 1–100 ручних інтервалів.')
        for w in supplied:
            try:
                start, end = (datetime.fromisoformat(w[k]) for k in ('starts_at','ends_at'))
                if start.utcoffset() is None or end.utcoffset() is None: raise ValueError()
                # Explicit offset must agree with station zone, including DST folds/gaps.
                for d in (start,end):
                    local = d.astimezone(tz)
                    if d.replace(tzinfo=None) != local.replace(tzinfo=None) or d.utcoffset()!=local.utcoffset(): raise ValueError()
                if start.date()!=end.date():fail('INVALID_WINDOW','Кожен інтервал польотів має починатися та завершуватися в межах одного дня за часом станції. Додайте окремий інтервал для кожного дня.')
                if end.timestamp()<=start.timestamp():fail('INVALID_WINDOW','Кінець інтервалу польотів має бути пізніше за початок.')
                if start.date()<date.fromisoformat(snapshot['start_date']):fail('INVALID_WINDOW','Інтервали польотів не можуть передувати даті початку кампанії.')
            except (ValueError, TypeError, KeyError):
                fail('INVALID_WINDOW', 'Використовуйте час у межах одного дня за часовим поясом станції з коректним зміщенням від UTC (з урахуванням літнього часу).')
            result.append((start,end))
    else:
        p = snapshot['planning_policy']
        first = date.fromisoformat(snapshot['start_date'])
        for n in range(p['window_days']):
            d = first + timedelta(days=n)
            result.append((datetime.combine(d, daytime.fromisoformat(p['window_start']),tz),datetime.combine(d,daytime.fromisoformat(p['window_end']),tz)))
    result.sort(key=lambda w:w[0].timestamp())
    if any(a[1].timestamp()>b[0].timestamp() for a,b in zip(result,result[1:])):
        fail('INVALID_WINDOW','Ручні інтервали не мають перетинатися.')
    source = 'weather_forecast_v1' if weather else 'manual' if supplied else ('planning_default_v1' if snapshot.get('flight_settings') else 'training_manual_default_v1')
    return [PlannedWindow(str(i+1),a.date().isoformat(),a.isoformat(),b.isoformat(),str(tz),source) for i,(a,b) in enumerate(result)]

def numeric(camera,key,minimum=0,maximum=math.inf):
    v=camera.get(key)
    if type(v) not in (float,int) or not math.isfinite(v) or not minimum<v<=maximum:
        fail('CAMERA_PROFILE_REQUIRED',f'Потрібно явно вказати коректне значення {key}.')
    return float(v)

def lines(g):
    if g.is_empty: return []
    if g.geom_type=='LineString': return [g] if g.length>1e-6 else []
    return [p for x in getattr(g,'geoms',[]) for p in lines(x)]

@dataclass
class AreaPlan:
    id: str
    name: str
    takeoff_id: str
    base: tuple[float, float]
    sorties: list
    duration: float
    coverage: float


def solve(value: PlannerInput, methods: PlanningMethods | None = None, *, experimental_policy=None):
    s=value.snapshot
    version = s.get('algorithm_version', PREVIOUS_VERSION)
    if version not in SUPPORTED_VERSIONS:
        fail('UNSUPPORTED_ALGORITHM','Відредагуйте або скопіюйте польотну кампанію для розрахунку поточною версією планувальника; збережені результати не змінюються.')
    if methods is None:
        methods = (PlanningMethods() if version == LEGACY_VERSION
                   else PlanningMethods(split='bounded_dp', schedule='uuid_fallback'))
    g, _=validate_geometry(s['geometry'])
    p=s.get('planning_policy')
    if not p or p.get('terrain')!='flat_ground_preview':fail('TERRAIN_REQUIRED','Виберіть модель поверхні в налаштуваннях польоту; рельєф невідомий.')
    if p != DEFAULT_POLICY and p != experimental_policy:
        fail('UNSUPPORTED_POLICY','Для планувальника потрібна політика руху версії v1.')
    drone=s['profiles']['drone'];cam=drone.get('camera')
    if not drone.get('planning_enabled') or not isinstance(cam,dict):fail('CAMERA_PROFILE_REQUIRED','Вибраний дрон не має підтримуваних характеристик камери.')
    if s.get('flight_settings'):
        from .drone_catalog import flight_settings
        cam={**cam, **flight_settings(cam, s['flight_settings'])}
    px=numeric(cam,'image_width_px')
    if 'diagonal_fov_deg' in cam:
        # Rectilinear nadir footprint from diagonal FOV and pixel aspect ratio.
        py=numeric(cam,'image_height_px');diagonal=2*math.tan(math.radians(numeric(cam,'diagonal_fov_deg',0,170))/2)
        sw,sh,focal=diagonal*px/math.hypot(px,py),diagonal*py/math.hypot(px,py),1.0
    else:
        sw=numeric(cam,'sensor_width_mm');sh=numeric(cam,'sensor_height_mm');focal=numeric(cam,'focal_length_mm')
    h=numeric(cam,'nominal_agl_m')
    if cam.get('gsd_m_per_px') is not None:h=numeric(cam,'gsd_m_per_px')*focal*px/sw
    side=numeric(cam,'side_overlap',-1,0.95);front=numeric(cam,'front_overlap',-1,0.95)
    if side<0 or front<0:fail('CAMERA_PROFILE_REQUIRED','Перекриття має бути в межах від 0 до 0,95.')
    speed=numeric(cam,'survey_speed_mps');transit=numeric(cam,'transit_speed_mps')
    fw,fh=h*sw/focal,h*sh/focal
    spacing = fw * (1 - side)
    # A distance trigger may leave a tail shorter than one interval after the
    # last frame. In new plans that tail must fit within half a frame.
    trigger = fh * (1 - max(front, .5) if version == VERSION else 1 - front)
    if cam.get('min_photo_interval_s'):
        speed=min(speed,trigger/numeric(cam,'min_photo_interval_s'))
    endurance=cam.get('endurance_s');budget=None
    if endurance is not None:
        endurance=numeric(cam,'endurance_s');reserve=numeric(cam,'reserve_fraction',0,0.9);budget=endurance*(1-reserve)
    allcoords=[v['coordinate'] for a in g['flight_areas']+g['exclusion_zones'] for v in a['vertices']]+[t['coordinate'] for t in g['takeoffs']]
    if not g['takeoffs']:fail('TAKEOFF_REQUIRED','Додайте точку зльоту.')
    if max(x[0] for x in allcoords)-min(x[0] for x in allcoords)>0.2 or max(x[1] for x in allcoords)-min(x[1] for x in allcoords)>0.2:fail('UNSUPPORTED_EXTENT','Планувальник підтримує ділянки розміром щонайбільше 0,2° за кожною віссю.')
    space = mission_space(g, p)
    forward, inverse = space.forward.transform, space.inverse.transform
    areas, survey, blocked, nav_blocked, free = space.areas, space.survey, space.blocked, space.restricted, space.free
    effective_survey = survey.difference(nav_blocked)
    acceleration = p['acceleration_mps2']
    pause = p['yaw_pause_s']
    if version == VERSION:
        pause = max(pause, 180 / NOMINAL_YAW_RATE_DPS)
        climb_s = rest_to_rest_time(h, p['climb_mps'], acceleration)
        descent_s = rest_to_rest_time(h, p['descent_mps'], acceleration)
    else:
        climb_s, descent_s = h / p['climb_mps'], h / p['descent_mps']

    def motion_time(distance, velocity):
        return rest_to_rest_time(distance, velocity, acceleration) + pause

    nav = Navigator(free, time.monotonic() + 120, methods.navigation,
                    lambda distance: motion_time(distance, transit), transit, methods.grid_step_m)
    available = windows(s)
    areas_to_schedule, global_covered = [], []
    geod = Geod(ellps='WGS84')
    overhead = climb_s + descent_s + p['land_s']
    swap = p['hot_swap_s'] if s['battery_hotswap'] else p['cold_swap_s']

    def connect(q, r):
        path = nav.path(q, r)
        return [(x, y, 'transit') for x, y in zip(path, path[1:]) if math.dist(x, y) > 1e-7]

    def legtime(leg):
        x, y, mode = leg
        return motion_time(math.dist(x, y), speed if mode == 'survey' else transit)

    for a in sorted((a for a in g['flight_areas'] if a['purpose']=='survey'),key=lambda a:a['id']):
        area=areas[a['id']];effective=area.difference(nav_blocked)
        if effective.is_empty:fail('EMPTY_SURVEY_AREA',f"{a['name']}: заборонені зони перекривають усю ділянку знімання.")
        verts={v['id']:forward(*v['coordinate']) for v in a['vertices']};edge=a.get('selected_edge')
        if not edge:fail('DIRECTION_REQUIRED',f"{a['name']}: виберіть ребро напрямку польоту.")
        start,end=(verts[k] for k in edge);angle=math.degrees(math.atan2(end[1]-start[1],end[0]-start[0]))
        rotated = rotate(effective, -angle, origin=(0, 0))
        cells = boustrophedon_cells(rotated, nav.check) if methods.coverage == 'bcd' else [rotated]
        units, footprints = [], []
        strip_count = 0

        def endpoint(x, y):
            point = rotate(Point(x, y), angle, origin=(0, 0))
            # Only correct sub-micrometre numerical drift at a segment boundary.
            closest = nearest_points(free, point)[0]
            if closest.distance(point) > 1e-6:
                fail('UNSAFE_SEGMENT', 'Відрізок знімання виходить за межі дозволеного простору.')
            return tuple(closest.coords[0])

        for cell in cells:
            minx, miny, maxx, maxy = cell.bounds
            n = max(1, math.ceil((maxy - miny) / spacing))
            strip_count += n
            if strip_count > 2000:
                fail('COMPLEXITY_LIMIT', 'Понад 2000 смуг; поділіть ділянку.')
            for i in range(n):
                nav.check()
                y = miny + (i + .5) * (maxy - miny) / n
                cut = cell.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))
                fragments = sorted(lines(cut), key=lambda line: line.bounds, reverse=bool(i % 2))
                for line in fragments:
                    x1, _, x2, _ = line.bounds
                    if x2 - x1 <= .002:
                        continue
                    x1 += .001
                    x2 -= .001
                    footprints.append(box(x1 - fh / 2, y - fw / 2, x2 + fh / 2, y + fw / 2))
                    count = max(1, math.ceil((x2 - x1) / 100))
                    points = [endpoint(x1 + (x2 - x1) * k / count, y) for k in range(count + 1)]
                    if i % 2:
                        points.reverse()
                    for q, r in zip(points, points[1:]):
                        if not nav.safe(q, r):
                            fail('UNSAFE_SEGMENT', 'Відрізок знімання виходить за межі дозволеного простору.')
                        units.append((q, r, 'survey'))
        if not units:fail('EMPTY_SURVEY_AREA','Не залишилося смуг знімання.')
        covered=unary_union(footprints).intersection(rotated)
        fraction=min(1.0, covered.area / rotated.area)
        if fraction<1-p['coverage_tolerance']:fail('COVERAGE_GAP',f"{a['name']}: частка непокритої площі {1-fraction:.4%}; поділіть ділянку або змініть профіль знімання.")
        global_covered.append(rotate(covered,angle,origin=(0,0)))
        bases = [(t['id'], tuple(forward(*t['coordinate']))) for t in g['takeoffs']]
        bases.sort(key=lambda item: (Point(item[1]).distance(area), item[0]))
        if version != VERSION:
            bases = bases[:1]
        transfers = [connect(previous[1], current[0]) for previous, current in zip(units, units[1:])]
        survey_times = [legtime(unit) for unit in units]
        transfer_times = [sum(map(legtime, legs)) for legs in transfers]

        def build_sorties(base):
            @cache
            def approach(i):
                return connect(base, units[i][0])

            @cache
            def return_legs(i):
                return connect(units[i][1], base)

            @cache
            def return_time(i):
                return sum(map(legtime, return_legs(i)))

            if version == VERSION:
                approach(0)
            breaks = sortie_breaks(lambda i: sum(map(legtime, approach(i))), survey_times,
                                   transfer_times, return_time, overhead, budget, swap,
                                   methods.split, nav.check)
            if breaks is None:
                fail('ENDURANCE_TOO_SHORT', 'Відрізки знімання неможливо розподілити між вильотами з безпечним поверненням за доступного ресурсу.')
            sorties = []
            start = 0
            for end in breaks:
                legs = list(approach(start))
                for i in range(start, end):
                    if i > start:
                        legs.extend(transfers[i - 1])
                    legs.append(units[i])
                legs.extend(return_legs(end - 1))
                sorties.append(legs)
                start = end
            return sorties

        rejection = None
        for takeoff_id, base in bases:
            try:
                sorties = build_sorties(base)
            except DomainError as error:
                if version != VERSION or error.code not in ('UNREACHABLE_TRANSIT', 'ENDURANCE_TOO_SHORT'):
                    raise
                # One reachable base is enough to distinguish a resource failure.
                if rejection is None or error.code == 'ENDURANCE_TOO_SHORT':
                    rejection = error
            else:
                break
        else:
            raise rejection
        duration = sum(overhead + sum(map(legtime, legs)) for legs in sorties) + swap * (len(sorties) - 1)
        areas_to_schedule.append(AreaPlan(a['id'], a['name'], takeoff_id, base, sorties, duration, fraction))

    schedule, blocked_index = schedule_areas(
        [area.duration for area in areas_to_schedule], available, swap, methods.schedule, nav.check,
    )
    if schedule is None:
        name = areas_to_schedule[blocked_index].name + ': ' if blocked_index is not None else ''
        fail('AREA_EXCEEDS_WINDOW', name + 'Не вдалося розмістити всі полігони у вікнах одного дрона. Знімання кожного полігона, повернення, посадки та заміни акумуляторів мають вкладатися в один інтервал одного дня.')

    routes = []
    for index, chosen, start_at in schedule:
        area_plan = areas_to_schedule[index]
        base, sorties = area_plan.base, area_plan.sorties
        points=[];distance=0.0;elapsed=0.0
        def point_at(x,alt,v,mode,duration_s,distance_m,actions,sortie):
            nonlocal elapsed
            points.append(PlannedWaypoint(len(points)+1,tuple(inverse(*x)),alt,'AGL',v,None,tuple(actions),duration_s,distance_m,mode,sortie,elapsed))
            elapsed+=duration_s
        for si,legs in enumerate(sorties,1):
            point_at(base,0,p['climb_mps'],'climb',climb_s,h,[{'type':'takeoff'}],si);distance+=h
            for q,r,mode in legs:
                if not nav.safe(q,r) or LineString([q,r]).intersects(blocked):fail('UNSAFE_SEGMENT','Перевірка повного маршруту не пройдена.')
                d=math.dist(q,r);distance+=d
                acts=[{'type':'stop_hover_yaw','seconds':pause},{'type':'camera_start' if mode=='survey' else 'camera_stop'}]
                if mode=='survey':acts[-1].update(trigger_distance_m=trigger,stream=cam.get('stream','training_RGB'))
                point_at(q,h,speed if mode=='survey' else transit,mode,legtime((q,r,mode)),d,acts,si)
            point_at(base,h,p['descent_mps'],'descent',descent_s,h,[{'type':'camera_stop'},{'type':'land'}],si);distance+=h
            dwell=p['land_s']+(swap if si<len(sorties) else 0)
            point_at(base,0,0,'ground',dwell,0,[{'type':'battery_swap','mode':'hot' if s['battery_hotswap'] else 'cold'}] if si<len(sorties) else [],si)
        for i in range(len(points)-1):
            q,r=points[i],points[i+1]
            heading=geod.inv(*q.coordinate,*r.coordinate)[0]%360 if q.coordinate!=r.coordinate else None
            if heading == 360:
                heading = 0.
            points[i]=replace(q,heading_deg=heading)
        stamp=datetime.fromtimestamp(start_at,timezone.utc).astimezone(ZoneInfo(s['timezone'])).isoformat()
        rid = str(uuid.uuid5(uuid.UUID(value.campaign_id), f'{value.revision}:{area_plan.id}'))
        routes.append(PlannedRoute(
            area_plan.id, area_plan.takeoff_id, len(routes) + 1, tuple(points), distance,
            area_plan.duration, len(sorties) if budget is not None else None, h, chosen.id,
            rid, area_plan.name, stamp, area_plan.coverage, spacing, trigger, fw / px,
            tuple(overhead + sum(map(legtime, legs)) for legs in sorties),
        ))
    return PlannerResult(value.campaign_id,value.revision,value.input_hash,'SUCCEEDED',tuple(routes),tuple(available),planner_version=version,
        gross_area_m2=survey.area,effective_area_m2=effective_survey.area,
        coverage_fraction=min(1.0, unary_union(global_covered).intersection(effective_survey).area / effective_survey.area),
        assumptions=('Власний евристичний алгоритм; глобальна оптимальність не гарантується.','Модель рівної поверхні; лише висота над землею, абсолютна й еліпсоїдальна висоти невідомі.',
        'Метрична проєкція AEQD; відстань ураховує горизонтальний політ, набір висоти та зниження.',
        ('Точки зльоту перевіряються за відстанню до полігона, далі за UUID; використовується перша досяжна точка з достатнім ресурсом.'
         if version == VERSION else 'Найближча точка зльоту визначається за відстанню до полігона знімання; за однакової відстані — за UUID, без запасного варіанта.'),
        ('Вікна заповнюються в порядку UUID; за відмови для 12 ділянок або менше перевіряються альтернативні порядки.'
         if methods.schedule == 'uuid_fallback' else 'Метод призначення вікон: ' + methods.schedule + '.'),
        ('Смуги розташовано рівномірно з кроком не більшим за заданий у профілі; рух змійкою.'
         if methods.coverage == 'scanline' else 'Окремі серії смуг у комірках декомпозиції Бустрофедона.'),
        'Метод транзиту: ' + methods.navigation + '.',
        ('Зупинка в кожній точці; розгін і гальмування на вертикальних та горизонтальних етапах, '
         f'час повороту не менший за час розвороту на 180° при {NOMINAL_YAW_RATE_DPS:g}°/с.'
         if version == VERSION else 'Зупинка в кожній точці маршруту; симетричні розгін і гальмування, поворот на місці; без зрізання кутів.'),
        f"Переліт: буфер знімання {p['transit_buffer_m']:g} м, буфер заборонених зон {p['nofly_buffer_m']:g} м, запас {p['clearance_m']:g} м та задані полігони перельоту.",
        ('Зафіксовані інтервали щоденного прогнозу; вхідні дані сервісу збережено в знімку польотної кампанії.' if s.get('window_policy')=='weather_forecast_v1' else 'Явно задані ручні інтервали за часом станції.' if 'manual_windows' in s else 'Планові інтервали: 09:00–17:00 за часом станції протягом 14 днів; без урахування погоди.'),
        ('Розподіл вильотів мінімізує плановий час для фіксованої послідовності до 256 ланок; '
         'для більших ділянок діє жадібний розподіл.' if methods.split == 'bounded_dp'
         else 'Метод розподілу вильотів: ' + methods.split + '.'),
        'Знімання кожного полігона має вкладатися в один інтервал одного дня для одного дрона; великі полігони потрібно поділити вручну.',
        'Покриття визначається за смугою знімання камери в надирі; допустима непокрита частка — до 0,5%.',
        'Для кожного маршруту — заряджений комплект акумуляторів; час заміни між маршрутами враховано в розкладі окремо від тривалості маршруту.',
        'Швидкість знімання обмежується мінімальним інтервалом між знімками камери, якщо його задано.',
        *(('Поздовжній крок кадрів не більший за половину довжини кадру, щоб знімок на відстані покрив кінець прямого проходу.',)
          if version == VERSION else ()),
        'Заявлена тривалість роботи стосується ідеальних умов; вибрані резерв і тривалість є плановими оцінками, а не виміряним станом акумулятора.'),
        unresolved_parameters=('terrain','AMSL','real_battery_state')+(() if budget else ('endurance',)),supported_export_formats=('diploma_route_json_v1',))

def plan(value, methods=None, *, experimental_policy=None):
    version = value.snapshot.get('algorithm_version', PREVIOUS_VERSION)
    version = version if version in SUPPORTED_VERSIONS else VERSION
    try:return solve(value, methods, experimental_policy=experimental_policy)
    except Problem as e:
        return PlannerResult(value.campaign_id,value.revision,value.input_hash,'BLOCKED',error_code=str(e.detail['code']),error_message=str(e.detail['message']),planner_version=version)
    except DomainError as e:
        return PlannerResult(value.campaign_id,value.revision,value.input_hash,'BLOCKED',error_code=e.code,error_message=e.message,planner_version=version)
