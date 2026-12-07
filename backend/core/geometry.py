"""Bounded WGS84 editor schema. Never repair invalid topology."""
import copy
import math
import uuid
from pyproj import Geod
from shapely.geometry import Polygon, Point
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from .api import Problem

GEOD = Geod(ellps="WGS84")

def bad(message, feature_id=None):
    raise Problem("INVALID_GEOMETRY", message, fields={feature_id: message} if feature_id else None)

def identifier(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        bad("Ідентифікатори об’єктів і вершин мають бути UUID.")

def point(value):
    if not isinstance(value, list) or len(value) != 2 or any(type(x) not in (int, float) or not math.isfinite(x) for x in value):
        bad("Координати мають бути скінченними числами [довгота, широта].")
    if not -180 <= value[0] <= 180 or not -85 <= value[1] <= 85:
        bad("Координати поза підтримуваним діапазоном WGS84 / вебкарти (широта ±85°).")
    return value

def metric_area(poly):
    if poly.is_empty:
        return 0.0
    if poly.geom_type == "Polygon":
        return abs(GEOD.geometry_area_perimeter(orient(poly, sign=1))[0])
    return sum(metric_area(p) for p in poly.geoms)

def validate_geometry(value, require_area=True):
    if not isinstance(value, dict) or value.get("crs") != "EPSG:4326":
        bad("Потрібна явно вказана система EPSG:4326; піксельні дані не підтримуються.")
    allowed = {"crs", "flight_areas", "exclusion_zones", "takeoffs", "evaluation_batches"}
    if set(value) - allowed:
        bad("Невідомі властивості геометрії або посилання на батьківські об’єкти.")
    data = copy.deepcopy(value)
    seen = set()
    for key in allowed - {"crs"}:
        rows = data.get(key)
        if not isinstance(rows, list) or len(rows) > 100:
            bad(f"{key}: допускається щонайбільше 100 елементів.")
        for row in rows:
            if not isinstance(row, dict): bad("Очікується об’єкт геометрії.")
            row["id"] = identifier(row.get("id"))
            if row["id"] in seen: bad("Повторний ідентифікатор об’єкта.")
            seen.add(row["id"])
            if not isinstance(row.get("name"), str) or not 1 <= len(row["name"].strip()) <= 150:
                bad("Потрібна назва об’єкта (1–150 символів).")
    batches = {x["id"] for x in data["evaluation_batches"]}
    for batch in data["evaluation_batches"]:
        if set(batch) - {"id", "name"}: bad("Неприпустимий батьківський об’єкт або властивості групи оцінювання.")
    shapes = {}
    vertex_seen = set()
    for key in ("flight_areas", "exclusion_zones"):
        for row in data[key]:
            permitted = {"id", "name", "vertices", "selected_edge", "eb_id", "purpose", "holes"} if key == "flight_areas" else {"id", "name", "vertices"}
            if set(row) - permitted: bad("Неприпустимий батьківський об’єкт або властивості полігона.")
            vertices = row.get("vertices")
            if not isinstance(vertices, list) or not 3 <= len(vertices) <= 1000: bad("Полігон має містити 3–1000 вершин (контур замикається автоматично).")
            coords, ids = [], []
            for v in vertices:
                if not isinstance(v, dict) or set(v) != {"id", "coordinate"}: bad("Некоректна вершина.")
                v["id"] = identifier(v["id"])
                if v["id"] in vertex_seen: bad("Повторний ідентифікатор вершини.")
                vertex_seen.add(v["id"])
                ids.append(v["id"])
                coords.append(point(v["coordinate"]))
            if any(coords[i] == coords[(i+1) % len(coords)] for i in range(len(coords))): bad("Ребро нульової довжини / повторна кінцева вершина.", row["id"])
            if max(p[0] for p in coords)-min(p[0] for p in coords) > 2 or max(p[1] for p in coords)-min(p[1] for p in coords) > 2: bad("Лише локальні ділянки: розмір полігона не має перевищувати 2 градуси або перетинати лінію зміни дат.")
            holes = row.get('holes', [])
            if not isinstance(holes,list) or len(holes)>100: bad('Допускається щонайбільше 100 отворів.',row['id'])
            for ring in holes:
                if not isinstance(ring,list) or not 3<=len(ring)<=1000: bad('Отвір має містити 3–1000 координат.',row['id'])
                for c in ring: point(c)
                if any(ring[i]==ring[(i+1)%len(ring)] for i in range(len(ring))): bad('Ребро отвору має нульову довжину.',row['id'])
            poly = Polygon(coords, holes)
            if not poly.is_valid or poly.area == 0: bad("Самоперетин або вироджений полігон; виправте вершини вручну.", row["id"])
            shapes[row["id"]] = poly
            if key == "flight_areas":
                if row.get("purpose") not in ("survey", "transit"): bad("Призначення ділянки має бути «знімання» або «переліт».")
                if row.get("eb_id") is not None and (not isinstance(row["eb_id"], str) or row["eb_id"] not in batches): bad("Група оцінювання має належати цій чернетці / польотній кампанії.", row["id"])
                edge = row.get("selected_edge")
                if edge is not None:
                    if not isinstance(edge, list) or len(edge) != 2 or edge[0] not in ids or edge[1] != ids[(ids.index(edge[0])+1)%len(ids)]: bad("Вибране ребро застаріло або не належить цьому полігону.", row["id"])
    for row in data["takeoffs"]:
        if set(row) != {"id", "name", "coordinate"}: bad("Неприпустимий батьківський об’єкт або властивості точки зльоту.")
        point(row["coordinate"])
    if require_area and not any(a["purpose"] == "survey" for a in data["flight_areas"]): bad("Потрібна принаймні одна ділянка знімання.")
    exclusions = unary_union([shapes[z["id"]] for z in data["exclusion_zones"]])
    if any(exclusions.covers(Point(t["coordinate"])) for t in data["takeoffs"]): bad("Точка зльоту має бути поза забороненою для польотів зоною.")
    metrics = []
    for row in data["flight_areas"]:
        poly = shapes[row["id"]]
        edge = row.get("selected_edge")
        bearing = None
        if edge:
            vertices = {v["id"]: v["coordinate"] for v in row["vertices"]}
            bearing = GEOD.inv(*vertices[edge[0]], *vertices[edge[1]])[0] % 360
        metrics.append({"id": row["id"], "gross_area_m2": metric_area(poly), "effective_area_m2": metric_area(poly.difference(exclusions)), "bearing_deg": bearing})
    survey = unary_union([shapes[a["id"]] for a in data["flight_areas"] if a["purpose"] == "survey"])
    return data, {"areas": metrics, "gross_area_m2": metric_area(survey), "effective_area_m2": metric_area(survey.difference(exclusions))}


def empty_geometry():
    return {"crs": "EPSG:4326", "flight_areas": [], "exclusion_zones": [], "takeoffs": [], "evaluation_batches": []}
