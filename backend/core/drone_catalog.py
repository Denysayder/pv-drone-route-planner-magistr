"""Published aircraft specifications and separately identified planning choices."""
import copy
import math
from .api import Problem

DJI_SOURCE = 'https://enterprise.dji.com/mavic-3-enterprise/specs'
M3T_CAMERA = {
    'source_type': 'manufacturer_specification', 'source_url': DJI_SOURCE,
    'aircraft_model': 'DJI Mavic 3T', 'stream': 'IR',
    'image_width_px': 640, 'image_height_px': 512,
    'pixel_pitch_um': 12, 'diagonal_fov_deg': 61,
    'min_photo_interval_s': 2, 'max_speed_mps': 15,
    'battery_options': {
        'standard': {'title': 'Інтелектуальний польотний акумулятор Mavic 3', 'max_flight_s': 2700, 'max_hover_s': 2280},
        'eu_c1': {'title': 'Акумулятор Enterprise (EU C1)', 'max_flight_s': 2160, 'max_hover_s': 1800},
    },
    # These are editable mission choices, not claims made by DJI or terrain data.
    'planning_defaults': {'nominal_agl_m': 45, 'survey_speed_mps': 3,
        'transit_speed_mps': 8, 'front_overlap': .8, 'side_overlap': .7,
        'reserve_fraction': .3, 'battery_variant': 'standard', 'endurance_s': 2280,
        'ground_model': 'level_at_takeoff'},
}


def real_profile(plant):
    return next((d for d in plant.drones.filter(active=True, planning_enabled=True).order_by('code')
                 if isinstance(d.camera, dict) and d.camera.get('source_type') == 'manufacturer_specification'), None)


def flight_settings(camera, supplied=None):
    defaults = camera.get('planning_defaults') if isinstance(camera, dict) else None
    if not defaults:
        if supplied is not None:
            raise Problem('INVALID_FLIGHT_SETTINGS', 'Цей дрон не підтримує зміну параметрів польоту.')
        return None
    if supplied is not None and (not isinstance(supplied, dict) or set(supplied) - set(defaults)):
        raise Problem('INVALID_FLIGHT_SETTINGS', 'Неприпустимі параметри польоту.')
    value = {**copy.deepcopy(defaults), **(supplied or {})}
    if value['ground_model'] != 'level_at_takeoff':
        raise Problem('TERRAIN_REQUIRED', 'Доступна модель рівної поверхні на висоті точки зльоту. Для слідування рельєфу потрібні дані геодезичного знімання.')
    variant = value['battery_variant']
    if not isinstance(variant, str) or variant not in camera['battery_options']:
        raise Problem('INVALID_FLIGHT_SETTINGS', 'Виберіть доступний варіант акумулятора.')
    battery = camera['battery_options'][variant]
    if not supplied or 'endurance_s' not in supplied:
        value['endurance_s'] = battery['max_hover_s']
    limits = {'nominal_agl_m': (5, 500), 'survey_speed_mps': (.1, camera['max_speed_mps']),
        'transit_speed_mps': (.1, camera['max_speed_mps']), 'front_overlap': (0, .95),
        'side_overlap': (0, .95), 'reserve_fraction': (.1, .9), 'endurance_s': (60, battery['max_hover_s'])}
    for key, (lo, hi) in limits.items():
        number = value[key]
        if type(number) not in (int, float) or not math.isfinite(number) or not lo <= number <= hi:
            raise Problem('INVALID_FLIGHT_SETTINGS', f'{key} має бути в межах від {lo} до {hi}.', fields={key: 'Поза допустимим діапазоном'})
    return value


def install_m3t():
    """Versioned catalog update. Existing input/result snapshots stay unchanged."""
    from .models import DroneProfile, Plant
    from django.db import transaction
    with transaction.atomic():
        drone, created = DroneProfile.objects.get_or_create(code='dji-mavic-3t-thermal', defaults={
            'title': 'DJI Mavic 3T — тепловізійне знімання', 'version': 1, 'camera': copy.deepcopy(M3T_CAMERA),
            'planning_enabled': True, 'provenance': f'DJI published Mavic 3T specifications; checked 2026-11-02. {DJI_SOURCE} Mission defaults are editable planning choices; no individual camera calibration is claimed.'})
        if not created and drone.camera != M3T_CAMERA:
            drone.version += 1
            drone.camera = copy.deepcopy(M3T_CAMERA)
            drone.planning_enabled = True
            drone.save(update_fields=['version', 'camera', 'planning_enabled'])
        plants = Plant.objects.filter(drones__code__in=['generic-m3t-uncalibrated', drone.code]).distinct()
        for plant in plants:
            plant.drones.add(drone)
            plant.drones.remove(*plant.drones.filter(code__in=['generic-m3t-uncalibrated', 'synthetic-camera-v1']))
            plant.packages.remove(*plant.packages.filter(code='synthetic-survey-v1'))
    return drone
