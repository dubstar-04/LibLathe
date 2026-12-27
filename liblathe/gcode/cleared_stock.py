import math

from liblathe.base.segmentgroup import StockPreview

# minimum distance the full insert must keep from uncut material for a withdrawal to be rapid
ENGAGEMENT_GAP = 0.05
MAX_ARC_STEP = math.pi / 36


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _hull(points):
    points = sorted(set(points))
    if len(points) < 3:
        return points
    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def _area(polygon):
    return abs(sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(polygon, polygon[1:] + polygon[:1]))) / 2


def _sample_outline(tool):
    """Return the tool outline with arcs replaced by chords and the largest chord sagitta."""
    outline = []
    sagitta = 0.0
    for segment in tool.getSegments():
        start = (segment.start.X, segment.start.Z)
        outline.append(start)
        if segment.bulge == 0:
            continue
        centre = segment.getCentrePoint()
        radius = segment.getRadius()
        sweep = 4 * math.atan(abs(segment.bulge))
        start_angle = math.atan2(start[1] - centre.Z, start[0] - centre.X)
        end_angle = start_angle + sweep
        if math.hypot(centre.X + radius * math.cos(end_angle) - segment.end.X,
                      centre.Z + radius * math.sin(end_angle) - segment.end.Z) > 1e-6 * max(1, radius):
            sweep = -sweep
        steps = max(1, math.ceil(abs(sweep) / MAX_ARC_STEP))
        sagitta = max(sagitta, radius * (1 - math.cos(abs(sweep) / (2 * steps))))
        for step in range(1, steps):
            angle = start_angle + sweep * step / steps
            outline.append((centre.X + radius * math.cos(angle), centre.Z + radius * math.sin(angle)))
    return outline, sagitta


class ClearedStock:
    """Conservative model of material the routed feeds have provably removed.

    The model starts as solid material over the tool's reach around the
    containment and removes only feed sweeps of the sampled insert hull, so it
    never reports more cleared stock than was cut. Arcs are not removed.
    Non-convex inserts disable certification, keeping every withdrawal a feed.
    """

    def __init__(self, containment, tool):
        outline, sagitta = _sample_outline(tool)
        hull = _hull(outline)
        self._stock = None
        if len(hull) < 3 or _area(hull) - _area(outline) > 1e-9 * max(1, _area(hull)):
            return
        self._tool = hull
        grow = ENGAGEMENT_GAP + sagitta
        self._probe = _hull([(x + dx, z + dz) for x, z in hull
                             for dx in (-grow, grow) for dz in (-grow, grow)])
        bounds = tool.boundbox()
        margin = 2 * ENGAGEMENT_GAP
        x_min = containment.XMin + bounds.XMin - margin
        x_max = containment.XMax + margin
        z_min = containment.ZMin + bounds.ZMin - margin
        z_max = containment.ZMax + bounds.ZMax + margin
        self._stock = StockPreview([(x_min, z_min), (x_max, z_min), (x_max, z_max), (x_min, z_max)])

    def copy(self):
        clone = ClearedStock.__new__(ClearedStock)
        clone.__dict__.update(self.__dict__)
        if self._stock is not None:
            clone._stock = self._stock.copy()
        return clone

    def remove(self, start, end):
        if self._stock is not None:
            self._stock.remove_feeds(self._tool, [(start.X, start.Z, end.X, end.Z)])

    def is_clear(self, start, end):
        """Return True when the insert can move start->end without nearing uncut material.

        Material the probe already touches at the start is ignored so pulling
        away from a just-cut wall is allowed, but the probe must be clear of
        material at the end so sliding along a face stays a feed.
        """
        if self._stock is None:
            return False
        at_end = self._stock.copy()
        at_end.remove_feeds(self._probe, [(end.X, end.Z, end.X, end.Z)])
        if self._stock.area - at_end.area > 1e-6:
            return False
        swept = self._stock.copy()
        swept.remove_feeds(self._probe, [(start.X, start.Z, start.X, start.Z)])
        before = swept.area
        swept.remove_feeds(self._probe, [(start.X, start.Z, end.X, end.Z)])
        return before - swept.area <= 1e-6
