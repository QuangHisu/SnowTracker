import math

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring

from .models import Coordinate

# Simplified island shoreline, intentionally excludes Laval and the South Shore.
# A service-area filter, not a cadastral boundary. See docs/DATA_AND_SCORING.md.
ISLAND = Polygon(
    [
        (-73.977, 45.408),
        (-73.943, 45.460),
        (-73.895, 45.495),
        (-73.845, 45.522),
        (-73.785, 45.542),
        (-73.718, 45.566),
        (-73.671, 45.604),
        (-73.615, 45.648),
        (-73.548, 45.687),
        (-73.478, 45.705),
        (-73.476, 45.686),
        (-73.508, 45.640),
        (-73.528, 45.594),
        (-73.539, 45.559),
        (-73.531, 45.521),
        (-73.548, 45.488),
        (-73.583, 45.459),
        (-73.640, 45.422),
        (-73.709, 45.406),
        (-73.780, 45.419),
        (-73.869, 45.407),
        (-73.938, 45.397),
        (-73.977, 45.408),
    ]
)
X = 111320 * math.cos(math.radians(45.5))
Y = 111320


def inside(c: Coordinate) -> bool:
    return ISLAND.covers(Point(c.longitude, c.latitude))


def project(c: Coordinate):
    return c.longitude * X, c.latitude * Y


def unproject(p):
    return Coordinate(latitude=p[1] / Y, longitude=p[0] / X)


def meters(a: Coordinate, b: Coordinate) -> float:
    return math.dist(project(a), project(b))


def route_chunks(coords: list[Coordinate], step=200):
    line = LineString([project(c) for c in coords])
    if line.length < 1:
        raise ValueError("Origin and destination are too close.")
    step = max(step, line.length / 160)
    for n in range(math.ceil(line.length / step)):
        part = substring(line, n * step, min((n + 1) * step, line.length))
        if part.geom_type == "LineString":
            yield (
                [unproject(c) for c in part.coords],
                part.length,
                part.interpolate(0.5, normalized=True),
            )


def decode_polyline(value: str) -> list[Coordinate]:
    points, index, lat, lon = [], 0, 0, 0
    while index < len(value):
        pair = []
        for _ in range(2):
            shift = result = 0
            while True:
                if index >= len(value) or shift > 30:
                    raise ValueError("Malformed route polyline")
                b = ord(value[index]) - 63
                index += 1
                if b < 0 or b > 63:
                    raise ValueError("Malformed route polyline")
                result |= (b & 31) << shift
                shift += 5
                if b < 32:
                    break
            pair.append(~(result >> 1) if result & 1 else result >> 1)
        lat += pair[0]
        lon += pair[1]
        points.append(Coordinate(latitude=lat / 1e5, longitude=lon / 1e5))
    if len(points) < 2:
        raise ValueError("Route polyline has fewer than two points")
    return points
