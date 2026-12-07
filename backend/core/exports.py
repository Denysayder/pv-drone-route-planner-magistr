UNITS = {'coordinate': 'degree', 'altitude': 'm', 'distance': 'm',
         'duration': 's', 'speed': 'm/s', 'heading': 'degree_true_north_clockwise',
         'area': 'm2', 'gsd': 'm/px'}


def dji_capability(source):
    camera = source.get('profiles', {}).get('drone', {}).get('camera') or {}
    known = camera.get('aircraft_model') == 'DJI Mavic 3T' and camera.get('stream') == 'IR'
    return {'available': False, 'format': 'dji_wpml_kmz', 'local_file_only': True,
            'reason_code': 'MISSION_ACTIONS_UNVERIFIED' if known else 'EXPORT_PROFILE_NOT_VERIFIED',
            'reason': ('Модель DJI Mavic 3T визначено, проте посадки, заміни акумуляторів і тепловізійне знімання не мають перевіреного відображення у WPML.'
                       if known else 'Профіль експорту для камери й дрона DJI не перевірено.'),
            'aircraft': 'Mavic 3T' if known else None,
            'drone_enum': 77 if known else None, 'drone_sub_enum': 1 if known else None,
            'payload_enum': 67 if known else None}


def qgroundcontrol_capability():
    return {'available': False, 'format': 'qgroundcontrol_plan', 'local_file_only': True,
            'reason_code': 'MISSION_SEMANTICS_UNVERIFIED',
            'reason': ('Файл QGroundControl не має перевіреного відображення зупинки й розвороту перед '
                       'зніманням, вибору потоку камери та наземних операцій між вильотами.')}
