"""A small made-up town for the British layout's tests, in tiles (x east, y south)."""
from types import SimpleNamespace

import numpy as np

from generator import pz_colors as C
from generator.osm import OSMFeature
from knoxbuild.areas import AreaIndex
from knoxbuild.uk import Layout
from knoxbuild.uk.mapdata import MapData


def ring(x0, y0, x1, y1):
    return [(y0, x0), (y0, x1), (y1, x1), (y1, x0), (y0, x0)]


def way(osm_id, tags, points):
    return OSMFeature(osm_id, "way", tags, points)


def node(osm_id, tags, x, y):
    return OSMFeature(osm_id, "node", tags, [(y, x)])


def street(osm_id, name, x0, y0, x1, y1, **tags):
    return way(osm_id, {"highway": "residential", "name": name, **tags}, [(y0, x0), (y1, x1)])


def town(real, drawn=None, size=120, heights=None):
    """(the Layout, the buildings as Generate leaves them, the ground with the streets painted)."""
    data = MapData.__new__(MapData)
    data.proj = SimpleNamespace(to_px=lambda lat, lon: (lon, lat), to_latlon=lambda x, y: (y, x),
                                width=size, height=size, meters_per_tile=1.0)
    data.real, data.drawn = list(real), list(drawn or real)
    layout = Layout(data, heights)
    layout.bng = lambda poly: poly
    layout.bng_point = lambda x, y: (x, y)
    layout.rail = np.zeros((size, size), bool)
    ground = np.zeros((size, size, 3), np.uint8)
    ground[:] = C.MEDIUM_GRASS
    for f in data.drawn:
        if "highway" in f.tags and f.tags["highway"] == "residential":
            (y0, x0), (y1, x1) = f.geometry[0], f.geometry[-1]
            half = 4
            ground[int(min(y0, y1)) - (half if y0 == y1 else 0):int(max(y0, y1)) + (half if y0 == y1 else 0),
                   int(min(x0, x1)) - (half if x0 == x1 else 0):int(max(x0, x1)) + (half if x0 == x1 else 0)] \
                = C.MEDIUM_ASPHALT
    features = []
    for f in data.drawn:
        if "building" in f.tags and f.kind == "way":
            features.append({"type": "Feature", "properties": {**f.tags, "osm_id": f.osm_id},
                             "geometry": {"type": "Polygon", "coordinates": [[[x, y] for y, x in f.geometry]]}})
    return layout, {"type": "FeatureCollection", "features": features}, ground


def no_areas():
    return AreaIndex([])


def carriage(ground):
    return np.all(ground == C.MEDIUM_ASPHALT, axis=2)


def placed_ring(feature):
    xs = [x for x, _y in feature["geometry"]["coordinates"][0]]
    ys = [y for _x, y in feature["geometry"]["coordinates"][0]]
    return min(xs), min(ys), max(xs), max(ys)
