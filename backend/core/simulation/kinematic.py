"""Bounded point-mass motion with a distance-triggered virtual camera."""

from dataclasses import asdict, dataclass
import math

from shapely import prepare
from shapely.geometry import LineString, Point

from ..motion import NOMINAL_YAW_RATE_DPS, rest_to_rest_time
from .mission import HORIZONTAL, POSITION_EPSILON_M, SimulationInputError

MAX_SAMPLES = 50_000
WAYPOINT_TOLERANCE_M = .25
SCHEDULE_EPSILON_S = 2e-6


@dataclass(frozen=True)
class Conditions:
    step_s: float = .2
    yaw_rate_dps: float = NOMINAL_YAW_RATE_DPS
    initial_heading_deg: float = 0.
    acceleration_scale: float = 1.
    wind_east_mps: float = 0.
    wind_north_mps: float = 0.
    battery_scale: float = 1.

    def __post_init__(self):
        bounds = {'step_s': (.05, .5), 'yaw_rate_dps': (10, 360),
                  'initial_heading_deg': (0, 360), 'acceleration_scale': (.1, 2),
                  'wind_east_mps': (-10, 10), 'wind_north_mps': (-10, 10),
                  'battery_scale': (.05, 1)}
        for key, (lo, hi) in bounds.items():
            value = getattr(self, key)
            if type(value) not in (float, int) or not lo <= value <= hi:
                raise SimulationInputError(f'{key} має бути в межах {lo}–{hi}.')

    @property
    def wind(self):
        return (self.wind_east_mps, self.wind_north_mps)


@dataclass(frozen=True)
class Motion:
    """Integral of a rest-to-rest velocity profile with acceleration and speed limits."""
    distance: float
    speed: float
    acceleration: float

    @property
    def ramp(self):
        return min(self.speed / self.acceleration, math.sqrt(self.distance / self.acceleration))

    @property
    def duration(self):
        return rest_to_rest_time(self.distance, self.speed, self.acceleration)

    def displacement(self, t, ramp, duration):
        t = min(t, duration)
        if t <= ramp:
            return .5 * self.acceleration * t**2
        if t >= duration - ramp:
            return self.distance - .5 * self.acceleration * (duration - t)**2
        return self.acceleration * ramp * (t - ramp / 2)


def angle_delta(target, current):
    return (target - current + 180) % 360 - 180


def deviation(point, segment):
    delta = [b - a for a, b in zip(segment.start, segment.target)]
    norm = sum(v * v for v in delta)
    if not norm:
        return math.dist(point, segment.start)
    u = sum((p - a) * v for p, a, v in zip(point, segment.start, delta)) / norm
    closest = (a + min(1., max(0., u)) * v for a, v in zip(segment.start, delta))
    return math.dist(point, closest)


class Flight:
    def __init__(self, mission, conditions):
        self.mission, self.conditions = mission, conditions
        self.pos = mission.segments[0].start
        self.heading = conditions.initial_heading_deg % 360
        self.t = self.sortie_start = 0.
        self.distance = self.squared_error_time = self.max_error = self.peak_speed = 0.
        self.samples, self.events, self.checkpoints, self.sorties = [], [], [], []
        self.violations = {}
        self.clearance = math.inf
        self.camera = None
        self.last_capture = -math.inf
        self.capture_remaining = 0.
        self.photos = self.missed_photos = 0
        self.energy = mission.endurance_s * conditions.battery_scale if mission.endurance_s is not None else None
        self.budget = self.energy * (1 - mission.reserve) if self.energy is not None else None
        self.reserve_exceeded = False
        self.envelope = mission.space.envelope.buffer(POSITION_EPSILON_M)
        self.free = mission.space.free.buffer(POSITION_EPSILON_M)
        self.blocked = mission.space.blocked
        self.survey_area = mission.space.areas[mission.area_id].buffer(POSITION_EPSILON_M)
        for shape in (self.envelope, self.free, self.blocked, self.survey_area):
            prepare(shape)

    def event(self, kind, segment, at=None, **data):
        self.events.append(dict(type=kind, t_s=self.t if at is None else at, sequence=segment.sequence,
                                sortie=segment.sortie, **data))

    def violation(self, kind, segment):
        if kind not in self.violations:
            self.violations[kind] = dict(count=0, first_t_s=self.t, first_sequence=segment.sequence)
        self.violations[kind]['count'] += 1

    def space_check(self, before, segment, phase):
        a, b = before[:2], self.pos[:2]
        swept = Point(a) if a == b else LineString([a, b])
        if not self.envelope.covers(swept):
            self.violation('OUTSIDE_ENVELOPE', segment)
        if not self.blocked.is_empty:
            self.clearance = min(self.clearance, swept.distance(self.blocked))
            if self.blocked.intersects(swept):
                self.violation('OBSTACLE_INTRUSION', segment)
            elif self.envelope.covers(swept) and not self.free.covers(swept):
                self.violation('CLEARANCE_LOST', segment)
        if phase == 'survey' and not self.survey_area.covers(swept):
            self.violation('OUTSIDE_SURVEY_AREA', segment)
        if min(before[2], self.pos[2]) < -POSITION_EPSILON_M or max(before[2], self.pos[2]) > self.mission.agl_m + POSITION_EPSILON_M:
            self.violation('ALTITUDE_LIMIT', segment)

    def capture(self, segment, pos, at):
        reason = None
        if at - self.last_capture < self.mission.camera_interval_s - 1e-8:
            reason = 'CAMERA_INTERVAL'
        elif not self.survey_area.covers(Point(pos[:2])) or abs(pos[2] - self.mission.agl_m) > WAYPOINT_TOLERANCE_M:
            reason = 'CAPTURE_OUTSIDE_SURVEY'
        if reason:
            self.missed_photos += 1
            self.violation(reason, segment)
        else:
            self.photos += 1
            self.last_capture = at
        self.event('capture_skipped' if reason else 'capture', segment, at=at, stream=segment.stream,
                   east_m=pos[0], north_m=pos[1], agl_m=pos[2], reason=reason)

    def camera_on(self, segment):
        profile = (segment.trigger_m, segment.stream)
        if self.camera != profile:
            self.camera = profile
            self.capture_remaining = segment.trigger_m
            self.event('camera_start', segment, stream=segment.stream, trigger_distance_m=segment.trigger_m)
            self.capture(segment, self.pos, self.t)
        else:
            self.event('camera_continue', segment, stream=segment.stream, trigger_distance_m=segment.trigger_m)

    def camera_off(self, segment):
        if self.camera is not None:
            self.event('camera_stop', segment)
            self.camera = None

    def sample(self, segment, phase, velocity, error):
        spent = self.sorties[-1]['elapsed_s'] if phase == 'battery_swap' else self.t - self.sortie_start
        self.samples.append(dict(t_s=self.t, east_m=self.pos[0], north_m=self.pos[1], agl_m=self.pos[2],
                                 ve_mps=velocity[0], vn_mps=velocity[1], vu_mps=velocity[2],
                                 heading_deg=self.heading, error_m=error, phase=phase,
                                 sequence=segment.sequence, sortie=segment.sortie,
                                 camera_active=self.camera is not None,
                                 remaining_budget_s=None if self.budget is None else self.budget - spent))

    def integrate(self, segment, phase, duration, motion=None, yaw=0, ground=False):
        ramp = motion.ramp if motion else 0.
        unit = [(b - a) / motion.distance for a, b in zip(segment.start, segment.target)] if motion else (0., 0., 0.)
        elapsed = displacement = 0.
        while elapsed < duration - 1e-9:
            if len(self.samples) >= MAX_SAMPLES or len(self.events) >= MAX_SAMPLES:
                raise SimulationInputError('Перевищено межу 50 000 відліків або подій. Поділіть маршрут.')
            dt = min(self.conditions.step_s, duration - elapsed)
            if not ground and phase != 'ground' and self.energy is not None:
                dt = min(dt, self.energy - (self.t - self.sortie_start))
                if dt <= 1e-9:
                    self.violation('BATTERY_DEPLETED', segment)
                    self.event('battery_depleted', segment)
                    return False
            next_elapsed = elapsed + dt
            advanced = motion.displacement(next_elapsed, ramp, duration) if motion else 0.
            before = self.pos
            velocity = [(advanced - displacement) * v / dt for v in unit]
            if phase not in ('ground', 'battery_swap'):
                # First-order position correction against a constant horizontal drift.
                # The wind input acts during horizontal motion, not during hover or vertical motion.
                previous_ref = tuple(a + displacement * v for a, v in zip(segment.start, unit))
                wind = self.conditions.wind if phase in ('survey', 'transit', 'return') else (0., 0.)
                for axis in range(2):
                    correction = max(-3., min(3., 1.5 * (previous_ref[axis] - before[axis])))
                    velocity[axis] += wind[axis] + correction
            self.pos = tuple(p + dt * v for p, v in zip(before, velocity))
            self.heading = (self.heading + math.copysign(min(abs(yaw), self.conditions.yaw_rate_dps * dt), yaw)) % 360
            yaw = angle_delta(segment.heading, self.heading) if segment.heading is not None and phase == 'yaw' else 0.
            self.t += dt
            if not ground and self.budget is not None and not self.reserve_exceeded and self.t - self.sortie_start > self.budget + 1e-8:
                self.reserve_exceeded = True
                self.violation('RESERVE_EXCEEDED', segment)
            self.space_check(before, segment, phase)
            if phase in ('survey', 'transit', 'return') and math.hypot(*velocity[:2]) > segment.speed + .1:
                self.violation('SPEED_EXCEEDED', segment)
            if phase == 'survey' and self.camera is not None:
                distance = math.dist(before[:2], self.pos[:2])
                while distance > 0 and self.capture_remaining <= distance + 1e-9:
                    fraction = min(1., self.capture_remaining / distance)
                    shot = tuple(a + fraction * (b - a) for a, b in zip(before, self.pos))
                    self.capture(segment, shot, self.t - dt * (1 - fraction))
                    self.capture_remaining += segment.trigger_m
                    if len(self.events) >= MAX_SAMPLES:
                        raise SimulationInputError('Перевищено межу 50 000 подій камери.')
                self.capture_remaining -= distance
            error = math.dist(self.pos, segment.start) if phase == 'yaw' else deviation(self.pos, segment)
            self.max_error = max(self.max_error, error)
            self.squared_error_time += error**2 * dt
            self.distance += math.dist(before, self.pos)
            self.peak_speed = max(self.peak_speed, math.hypot(*velocity[:2]))
            self.sample(segment, phase, velocity, error)
            elapsed, displacement = next_elapsed, advanced
        return True

    def checkpoint(self, segment):
        miss = math.dist(self.pos, segment.target)
        reached = miss <= WAYPOINT_TOLERANCE_M
        if not reached:
            self.violation('WAYPOINT_MISSED', segment)
        self.checkpoints.append(dict(sequence=segment.sequence, sortie=segment.sortie,
                                     t_s=self.t, error_m=miss, reached=reached))
        return reached

    def execute(self):
        settled = True
        for segment in self.mission.segments:
            if segment.mode == 'climb':
                if not settled:
                    break
                self.sortie_start = self.t
                self.reserve_exceeded = False
                settled = False
                self.event('takeoff', segment)
                self.sample(segment, 'climb', (0., 0., 0.), deviation(self.pos, segment))
            if segment.mode in HORIZONTAL:
                if segment.mode != 'survey':
                    self.camera_off(segment)
                yaw = angle_delta(segment.heading, self.heading)
                pause = max(segment.pause_s, abs(yaw) / self.conditions.yaw_rate_dps)
                if not self.integrate(segment, 'yaw', pause, yaw=yaw):
                    break
                if segment.mode == 'survey':
                    self.camera_on(segment)
            if segment.mode == 'descent':
                self.camera_off(segment)
                self.event('landing_started', segment)
            if segment.mode == 'ground':
                if not settled:
                    break
                if not self.integrate(segment, 'ground', self.mission.landing_s):
                    break
                used = self.t - self.sortie_start
                self.sorties.append(dict(sortie=segment.sortie, elapsed_s=used, budget_s=self.budget,
                                         margin_s=None if self.budget is None else self.budget - used, landed=True))
                if segment.swap:
                    self.event('battery_swap_started', segment, mode=segment.swap)
                    self.integrate(segment, 'battery_swap', segment.planned_s - self.mission.landing_s, ground=True)
                    self.event('battery_swapped', segment, mode=segment.swap)
                self.checkpoint(segment)
                continue
            motion = Motion(segment.distance, segment.speed, self.mission.acceleration * self.conditions.acceleration_scale)
            if not self.integrate(segment, segment.phase, motion.duration, motion):
                break
            reached = self.checkpoint(segment)
            if segment.mode == 'descent':
                settled = reached and self.pos[2] <= POSITION_EPSILON_M
                self.event('landed' if settled else 'landing_missed', segment)
        if len(self.checkpoints) < len(self.mission.segments):
            self.violation('ROUTE_INCOMPLETE', segment)
            if not self.sorties or self.sorties[-1]['sortie'] != segment.sortie:
                used = self.t - self.sortie_start
                self.sorties.append(dict(sortie=segment.sortie, elapsed_s=used, budget_s=self.budget,
                                         margin_s=None if self.budget is None else self.budget - used, landed=False))
        if self.t > self.mission.window_s + SCHEDULE_EPSILON_S:
            self.violation('WINDOW_OVERRUN', segment)
        if self.mission.next_route_s is not None and self.t > self.mission.next_route_s + SCHEDULE_EPSILON_S:
            self.violation('NEXT_ROUTE_CONFLICT', segment)
        return self.report()

    def report(self):
        # Transform all sample positions in one pass for the route viewer.
        lon, lat = self.mission.space.inverse.transform([x['east_m'] for x in self.samples],
                                                         [x['north_m'] for x in self.samples])
        for sample, x, y in zip(self.samples, lon, lat):
            sample['coordinate'] = [x, y]
        return dict(engine='kinematic-v1', route_id=self.mission.route_id, conditions=asdict(self.conditions),
                    verdict='failed' if self.violations else 'limited' if self.budget is None else 'passed',
                    metrics=dict(planned_s=self.mission.planned_s, elapsed_s=self.t,
                                 duration_delta_s=self.t - self.mission.planned_s, window_s=self.mission.window_s,
                                 next_route_limit_s=self.mission.next_route_s,
                                 planned_distance_m=sum(s.distance for s in self.mission.segments), distance_m=self.distance,
                                 max_error_m=self.max_error,
                                 rms_error_m=math.sqrt(self.squared_error_time / self.t) if self.t else 0.,
                                 peak_horizontal_speed_mps=self.peak_speed,
                                 checkpoints_total=len(self.mission.segments),
                                 checkpoints_reached=sum(c['reached'] for c in self.checkpoints),
                                 obstacle_clearance_m=None if math.isinf(self.clearance) else self.clearance,
                                 captures=self.photos, captures_skipped=self.missed_photos),
                    violations=self.violations, sorties=self.sorties, checkpoints=self.checkpoints,
                    events=self.events, telemetry=self.samples)


def simulate(mission, conditions=None):
    return Flight(mission, conditions or Conditions()).execute()
