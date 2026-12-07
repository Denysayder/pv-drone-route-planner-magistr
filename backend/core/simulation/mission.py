"""Convert outgoing WGS84/AGL waypoints into an executable local mission."""

from dataclasses import dataclass
from datetime import datetime
import math

from ..drone_catalog import flight_settings
from ..api import Problem
from ..geometry import validate_geometry
from ..mission_space import MissionSpace, mission_space

POSITION_EPSILON_M = 3e-6
HORIZONTAL = ('survey', 'transit')


class SimulationInputError(ValueError):
    """The saved data cannot be interpreted without changing its meaning."""


@dataclass(frozen=True)
class Segment:
    sequence: int
    sortie: int
    mode: str
    phase: str
    start: tuple
    target: tuple
    speed: float
    heading: float | None
    planned_s: float
    pause_s: float = 0
    trigger_m: float | None = None
    stream: str | None = None
    swap: str | None = None

    @property
    def distance(self):
        return math.dist(self.start, self.target)


@dataclass(frozen=True)
class Mission:
    route_id: str
    segments: tuple[Segment, ...]
    space: MissionSpace
    area_id: str
    agl_m: float
    acceleration: float
    landing_s: float
    endurance_s: float | None
    reserve: float | None
    camera_interval_s: float
    planned_s: float
    window_s: float
    next_route_s: float | None


def number(value, label, minimum=0):
    if type(value) not in (float, int) or not math.isfinite(value) or value < minimum:
        raise SimulationInputError(f'Некоректне значення параметра {label}.')
    return float(value)


def require(condition, message):
    if not condition:
        raise SimulationInputError(message)


def convert(source, route, windows, next_start=None):
    try:
        return _convert(source, route, windows, next_start)
    except Problem as error:
        raise SimulationInputError(str(error.detail['message'])) from error
    except (KeyError, TypeError, IndexError, StopIteration, OverflowError) as error:
        raise SimulationInputError('Маршрут або його вхідний знімок має неповну схему.') from error
    except ValueError as error:
        if isinstance(error, SimulationInputError):
            raise
        raise SimulationInputError('Некоректний час початку або межа вікна польоту.') from error


def _convert(source, route, windows, next_start):
    policy = source['planning_policy']
    require(policy['terrain'] == 'flat_ground_preview' and policy['version'] == 1,
            'Симуляція підтримує політику рівної поверхні v1.')
    geo, _ = validate_geometry(source['geometry'])
    space = mission_space(geo, policy)
    points = route['waypoints']
    require(points and [p['sequence'] for p in points] == list(range(1, len(points) + 1)),
            'Порядок контрольних точок має бути послідовним.')
    agl = number(route['nominal_agl_m'], 'AGL', POSITION_EPSILON_M)
    takeoff = next(t for t in geo['takeoffs'] if t['id'] == route['takeoff_id'])
    base = (*space.forward.transform(*takeoff['coordinate']), 0.)
    require(any(a['id'] == route['area_id'] and a['purpose'] == 'survey' for a in geo['flight_areas']),
            'Для маршруту потрібна збережена ділянка знімання.')
    camera = source['profiles']['drone']['camera']
    if source.get('flight_settings'):
        camera = {**camera, **flight_settings(camera, source['flight_settings'])}
    endurance = camera.get('endurance_s')
    if endurance is not None:
        endurance = number(endurance, 'endurance_s', POSITION_EPSILON_M)
        reserve = number(camera['reserve_fraction'], 'reserve_fraction', POSITION_EPSILON_M)
        require(reserve < 1, 'Резерв ресурсу має бути меншим за одиницю.')
    else:
        reserve = None
    interval = number(camera.get('min_photo_interval_s') or 0, 'min_photo_interval_s')
    acceleration = number(policy['acceleration_mps2'], 'acceleration_mps2', POSITION_EPSILON_M)
    landing = number(policy['land_s'], 'land_s')
    window = next(w for w in windows if w['id'] == route['window_id'])
    start, left, right = (datetime.fromisoformat(value) for value in
                          (route['starts_at'], window['starts_at'], window['ends_at']))
    require(all(t.utcoffset() is not None for t in (start, left, right)) and left <= start < right,
            'Початок маршруту має належати збереженому вікну з часовим поясом.')
    next_route_s = None
    if next_start is not None:
        next_date = datetime.fromisoformat(next_start)
        require(next_date.utcoffset() is not None and next_date > start,
                'Початок наступного маршруту має бути пізнішим за поточний.')
        mode = 'hot' if source['battery_hotswap'] else 'cold'
        next_route_s = next_date.timestamp() - start.timestamp() - policy[f'{mode}_swap_s']
    coords = []
    for p in points:
        lon, lat = (number(v, 'WGS84', -180) for v in p['coordinate'])
        require(abs(lon) <= 180 and abs(lat) <= 90 and p['altitude_reference'] == 'AGL',
                'Очікуються координати довгота–широта WGS84 та висота AGL.')
        coords.append((*space.forward.transform(lon, lat), number(p['altitude_m'], 'AGL')))
    require(all(math.isfinite(v) for coordinate in coords for v in coordinate), 'Помилка проєкції WGS84.')
    segments = []
    elapsed = 0.
    index = 0
    sortie = 1
    while index < len(points):
        end = next((i + 1 for i in range(index, len(points))
                    if points[i]['segment_kind'] == 'ground'), len(points))
        modes = [p['segment_kind'] for p in points[index:end]]
        require(len(modes) >= 4 and modes[0] == 'climb' and modes[-2:] == ['descent', 'ground']
                and 'survey' in modes and all(m in HORIZONTAL for m in modes[1:-2]),
                'Кожен виліт має містити зліт, знімання, повернення та завершену посадку.')
        require(all(abs(a - b) <= POSITION_EPSILON_M for a, b in zip(coords[index], base))
                and math.dist(coords[end - 1], base) <= POSITION_EPSILON_M,
                'Початок і завершення вильоту мають збігатися з базою.')
        last_survey = end - 1 - modes[::-1].index('survey')
        for i in range(index, end):
            p = points[i]
            mode = modes[i - index]
            phase = 'return' if mode == 'transit' and i > last_survey else mode
            require(p['sortie'] == sortie, 'Вильоти мають бути послідовними.')
            at = coords[i]
            target = at if mode == 'ground' else coords[i + 1]
            expected_alt = 0 if mode in ('climb', 'ground') else agl
            require(abs(at[2] - expected_alt) <= POSITION_EPSILON_M, 'Висота точки не відповідає етапу вильоту.')
            if mode in ('climb', 'descent'):
                require(math.dist(at[:2], target[:2]) <= POSITION_EPSILON_M,
                        'Вертикальний етап має виконуватися над базою.')
            heading, pause, trigger, stream, swap = None, 0., None, None, None
            actions = p['actions']
            types = [action['type'] for action in actions]
            if mode in HORIZONTAL:
                require(types == ['stop_hover_yaw', 'camera_start' if mode == 'survey' else 'camera_stop'],
                        'Невідома послідовність дій горизонтального етапу.')
                heading = number(p['heading_deg'], 'heading_deg')
                require(heading <= 360 and math.dist(at[:2], target[:2]) > POSITION_EPSILON_M,
                        'Горизонтальний етап потребує курсу й відмінних координат.')
                heading %= 360
                pause = number(actions[0]['seconds'], 'stop_hover_yaw.seconds')
                if mode == 'survey':
                    trigger = number(actions[1]['trigger_distance_m'], 'trigger_distance_m', POSITION_EPSILON_M)
                    stream = actions[1]['stream']
                    require(isinstance(stream, str) and stream and stream == camera.get('stream', 'training_RGB'),
                            'Потік камери не відповідає профілю збереженої місії.')
            else:
                swap = ('hot' if source['battery_hotswap'] else 'cold') if mode == 'ground' and end < len(points) else None
                expected = {'climb': ['takeoff'], 'descent': ['camera_stop', 'land'],
                            'ground': ['battery_swap'] if swap else []}[mode]
                require(p['heading_deg'] is None and types == expected
                        and (not swap or actions[0]['mode'] == swap), 'Невідома вертикальна або наземна дія.')
            speed = number(p['speed_mps'], 'speed_mps', 0 if mode == 'ground' else POSITION_EPSILON_M)
            duration = number(p['duration_s'], 'duration_s')
            if mode == 'ground':
                require(speed == 0 and math.isclose(duration, landing + (policy[f'{swap}_swap_s'] if swap else 0),
                        abs_tol=1e-6), 'Збережена тривалість посадки або заміни некоректна.')
            require(math.isclose(number(p['elapsed_s'], 'elapsed_s'), elapsed, abs_tol=1e-6),
                    'Часові позначки точок не узгоджені з тривалістю етапів.')
            elapsed += duration
            segments.append(Segment(p['sequence'], sortie, mode, phase, at, target, speed, heading, duration,
                                    pause, trigger, stream, swap))
        index = end
        sortie += 1
    planned = number(route['duration_s'], 'duration_s')
    require(math.isclose(elapsed, planned, abs_tol=1e-6), 'Планова тривалість маршруту не узгоджена з точками.')
    return Mission(route['id'], tuple(segments), space, route['area_id'], agl, acceleration, landing,
                   endurance, reserve, interval, planned, right.timestamp() - start.timestamp(), next_route_s)
