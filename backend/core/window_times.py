"""Resolve editable wall-clock times before freezing offset-aware planner inputs."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from .api import Problem


def manual_window_times(value, zone):
    tz = ZoneInfo(zone)
    if not isinstance(value, list) or not 1 <= len(value) <= 100:
        raise Problem('INVALID_WINDOW', 'Задайте 1–100 інтервалів польотів.')
    result = []
    for index, window in enumerate(value, 1):
        normalized = {}
        for key in ('starts_at', 'ends_at'):
            try:
                stamp = datetime.fromisoformat(window[key].strip())
            except (ValueError, TypeError, KeyError, AttributeError):
                raise Problem('INVALID_WINDOW', f'Інтервал {index}: введіть коректні дату й час початку та завершення.')
            if stamp.utcoffset() is None:
                # A local hour may be absent or repeated at a DST transition.
                # Round-trip via UTC; assigning tzinfo alone accepts nonexistent times.
                candidates = {}
                for fold in (0, 1):
                    local = stamp.replace(tzinfo=tz, fold=fold)
                    back = local.astimezone(timezone.utc).astimezone(tz)
                    if back.replace(tzinfo=None) == stamp:
                        candidates[local.utcoffset()] = local
                if not candidates:
                    raise Problem('INVALID_WINDOW', f'Інтервал {index}: {stamp.isoformat()} не існує в часовому поясі {zone} через переведення годинника. Виберіть інший час.')
                if len(candidates) > 1:
                    choices = ' або '.join(x.isoformat() for x in candidates.values())
                    raise Problem('INVALID_WINDOW', f'Інтервал {index}: ця година повторюється двічі в часовому поясі {zone}. Укажіть зміщення від UTC: {choices}.')
                stamp = next(iter(candidates.values()))
            normalized[key] = stamp.isoformat()
        result.append(normalized)
    return result
