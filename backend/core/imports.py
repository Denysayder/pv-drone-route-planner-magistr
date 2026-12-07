import json
import hashlib
import uuid
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlsplit
from defusedxml import ElementTree
from django.conf import settings
from django.core.cache import cache
from rest_framework.views import APIView
from rest_framework.response import Response
from .api import Problem
from .campaigns import owned
from .geometry import empty_geometry, validate_geometry, point


def parse_kml(text):
    if not isinstance(text, str) or len(text.encode('utf-8')) > 512 * 1024:
        raise Problem("KML_TOO_LARGE", "Максимальний розмір KML — 512 КіБ.", 413)
    try:
        root = ElementTree.fromstring(text, forbid_dtd=True, forbid_entities=True, forbid_external=True)
        local = lambda tag: tag.rsplit('}', 1)[-1]
        tags = {local(e.tag) for e in root.iter()}
        if local(root.tag) != 'kml' or tags & {'NetworkLink', 'Link', 'href', 'Point', 'LineString', 'Model', 'Track', 'GroundOverlay', 'innerBoundaryIs'}:
            raise ValueError("Підтримуються лише зовнішні контури полігонів; отвори, посилання та інша геометрія не допускаються.")
        polygons = [e for e in root.iter() if local(e.tag) == 'Polygon']
        if not 1 <= len(polygons) <= 100: raise ValueError("Очікується 1–100 полігонів.")
        g = empty_geometry()
        for index, polygon in enumerate(polygons):
            outer = [e for e in polygon if local(e.tag) == 'outerBoundaryIs']
            rings = [e for e in polygon.iter() if local(e.tag) == 'LinearRing']
            coords = [e for e in polygon.iter() if local(e.tag) == 'coordinates']
            if len(outer) != 1 or len(rings) != 1 or len(coords) != 1: raise ValueError("Для кожного полігона потрібен один зовнішній замкнений контур.")
            points = []
            for token in (coords[0].text or '').split():
                numbers = token.split(',')
                if len(numbers) not in (2, 3): raise ValueError("Некоректні координати.")
                if len(numbers) == 3 and float(numbers[2]) != 0: raise ValueError("Ненульова висота не підтримується; імпортуйте наземний контур.")
                points.append([float(numbers[0]), float(numbers[1])])
            if len(points) < 4 or points[0] != points[-1]: raise ValueError("Контур LinearRing у KML має бути явно замкненим.")
            vertices = [{"id": str(uuid.uuid4()), "coordinate": p} for p in points[:-1]]
            g['flight_areas'].append({"id": str(uuid.uuid4()), "name": f"Імпортована ділянка {index+1}", "vertices": vertices, "selected_edge": None, "purpose": "survey", "eb_id": None})
        return validate_geometry(g)
    except Problem:
        raise
    except Exception as exc:
        raise Problem("INVALID_KML", "Некоректний або непідтримуваний KML: " + (str(exc)[:180] if any("а" <= c.lower() <= "я" for c in str(exc)) else "Перевірте XML, координати та замкнені контури полігонів."))

class KmlPreviewView(APIView):
    def post(self, request, analysis_id):
        owned(request, analysis_id)
        if not isinstance(request.data, dict) or set(request.data) != {'filename', 'text'}:
            raise Problem("INVALID_KML", "Потрібні назва файлу та текст.")
        filename = request.data['filename']
        if not isinstance(filename, str) or not filename.lower().endswith('.kml'):
            raise Problem("UNSUPPORTED_FORMAT", "Використовуйте полігони у файлі .kml. Архіви KMZ не підтримуються.")
        geometry, metrics = parse_kml(request.data['text'])
        return Response({"geometry": geometry, "metrics": metrics, "preview_only": True})

class GeocodeView(APIView):
    def get(self, request):
        q = request.query_params.get('q', '').strip()[:200]
        try:
            values = [float(x.strip()) for x in q.split(',')]
            if len(values) == 2:
                point(values)
                return Response({"results": [{"label": q + ' (довгота, широта)', "coordinate": values}], "address_available": bool(settings.GEOCODER_URL)})
        except ValueError:
            pass
        if not settings.GEOCODER_URL:
            return Response({"results": [], "address_available": False, "message": "Сервіс пошуку адрес не налаштовано. Введіть довготу та широту."})
        if not q: return Response({"results": [], "address_available": True})
        key = 'geocode:' + hashlib.sha256((settings.GEOCODER_URL + '\n' + q.casefold()).encode()).hexdigest()
        results = cache.get(key)
        if results is None:
            try:
                separator = '&' if '?' in settings.GEOCODER_URL else '?'
                params = {'q': q, 'limit': 5}
                # Photon rejects unknown parameters; only Nominatim needs format.
                if urlsplit(settings.GEOCODER_URL).path.rstrip('/').endswith(('/search', '/search.php')):
                    params['format'] = 'json'
                url = settings.GEOCODER_URL + separator + urlencode(params)
                with urlopen(Request(url, headers={'User-Agent': 'DiplomaTrainingEditor/1.0', 'Accept-Language': 'uk'}), timeout=3) as response:
                    raw = response.read(65537)
                    if len(raw) > 65536: raise ValueError('Provider response too large')
                    rows = json.loads(raw)
                if isinstance(rows, dict):
                    # Photon returns GeoJSON; preserve WGS84 longitude, latitude.
                    results = []
                    for row in rows['features'][:5]:
                        p = row['properties']
                        street = ' '.join(str(p[k]) for k in ('street', 'housenumber') if p.get(k))
                        locality = ' '.join(str(p[k]) for k in ('postcode', 'city') if p.get(k))
                        parts = [p.get('name'), street, locality, p.get('county'), p.get('state'), p.get('country')]
                        label = ', '.join(dict.fromkeys(str(s) for s in parts if s))
                        results.append({"label": label[:300], "coordinate": point(row['geometry']['coordinates'])})
                else:
                    # Keep existing custom Nominatim providers compatible.
                    results = [{"label": str(r['display_name'])[:300], "coordinate": point([float(r['lon']), float(r['lat'])])} for r in rows[:5]]
                cache.set(key, results, 300)
            except Exception:
                raise Problem("GEOCODER_UNAVAILABLE", "Час пошуку адреси вичерпано або сервіс недоступний; пошук за координатами працює.", 503)
        return Response({"results": results, "address_available": True})
