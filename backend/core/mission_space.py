"""Metric flight geometry shared by the planner and the execution verifier."""

from dataclasses import dataclass

from pyproj import CRS, Transformer
from shapely.geometry import Polygon
from shapely.ops import transform, unary_union


@dataclass(frozen=True)
class MissionSpace:
    forward: Transformer
    inverse: Transformer
    areas: dict
    survey: object
    envelope: object
    blocked: object
    restricted: object
    free: object


def mission_space(geometry, policy):
    flight_areas = geometry['flight_areas']
    zones = geometry['exclusion_zones']
    coordinates = [v['coordinate'] for area in flight_areas + zones for v in area['vertices']]
    coordinates.extend(t['coordinate'] for t in geometry['takeoffs'])
    lon, lat = (sum(axis) / len(axis) for axis in zip(*coordinates))
    crs = CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m')
    forward = Transformer.from_crs(4326, crs, always_xy=True)
    inverse = Transformer.from_crs(crs, 4326, always_xy=True)

    def polygon(area):
        return transform(forward.transform, Polygon([v['coordinate'] for v in area['vertices']], area.get('holes', [])))

    areas = {area['id']: polygon(area) for area in flight_areas}
    survey = unary_union([areas[a['id']] for a in flight_areas if a['purpose'] == 'survey'])
    blocked = unary_union([polygon(z) for z in zones]).buffer(policy['nofly_buffer_m'], join_style=2)
    holes = unary_union([Polygon(ring) for area in areas.values() for ring in area.interiors])
    blocked = unary_union([blocked, holes])
    restricted = blocked.buffer(policy['clearance_m'], join_style=2)
    envelope = unary_union([survey.buffer(policy['transit_buffer_m'], join_style=2),
                            *[areas[a['id']] for a in flight_areas if a['purpose'] == 'transit']])
    return MissionSpace(forward, inverse, areas, survey, envelope, blocked, restricted, envelope.difference(restricted))
