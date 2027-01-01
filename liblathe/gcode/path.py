import math
from enum import Enum

from liblathe.gcode.command import Command
from liblathe.base.point import Point
from liblathe.base.segment import Segment
from liblathe.base.segmentgroup import StockPreview

# minimum distance the whole insert must keep from uncut material for a withdrawal to be rapid
ENGAGEMENT_GAP = 0.05
MAX_ARC_STEP = math.pi / 36


def uncut_stock(limits, tool, tool_bounds):
    """Return (outline, chord_error, stock) for tracking what a path's own feeds have cut.

    Stock starts solid over the containment and the insert's reach below and behind
    it, and only straight feeds remove it, so it never shows more cleared material
    than was cut. Beyond the outer radius and front face is air, as for rapids.
    Non-convex inserts return no stock, keeping every withdrawal a feed.
    """
    points, sagitta = tool.sampleOutline(MAX_ARC_STEP)
    outline = [(point.X, point.Z) for point in points]
    if not StockPreview.is_convex(outline):
        return outline, sagitta, None
    margin = 2 * ENGAGEMENT_GAP
    x_min = limits.XMin + tool_bounds.XMin - margin
    x_max = limits.XMax + margin
    z_min = limits.ZMin + tool_bounds.ZMin - margin
    z_max = limits.ZMax + margin
    stock = StockPreview([(x_min, z_min), (x_max, z_min), (x_max, z_max), (x_min, z_max)])
    return outline, sagitta, stock


class RoutingDirection(Enum):
    AUTO = "Auto"
    RADIAL = "Radial"
    AXIAL = "Axial"


class Path:
    """Container Group for gcode path commands"""

    def __init__(self):
        self.commands = []
        self._uncut = None

        cmd = Command('G18')  # xz plane
        self.commands.append(cmd)

    def get_min_retract_x(self, segment, pass_segments, operation):
        """ returns the minimum x retract based on the current segments and the partSegments """

        # partSegments = partSegmentGroup.getSegments()
        currentIdx = pass_segments.index(segment)
        x_values = []

        # get the XMax from the current pass segments
        for idx, seg in enumerate(pass_segments):
            x_values.extend([seg.Boundbox().XMin, seg.Boundbox().XMax])
            if idx == currentIdx:
                break

        # get the XMax from the part segments up to the z position of the current segment
        seg_ZMax = segment.Boundbox().ZMax
        for part_seg in operation.partSegmentGroup.getSegments():

            part_seg_ZMax = part_seg.Boundbox().ZMax
            x_values.extend([part_seg.Boundbox().XMin, part_seg.Boundbox().XMax])

            if part_seg_ZMax < seg_ZMax:
                break

        min_retract_x = max(x_values, key=abs)
        return min_retract_x

    def previous_segment_connected(self, segments, segment):
        """returns bool if segment is connect to the previous segment"""

        currentIdx = segments.index(segment)
        previousIdx = currentIdx - 1

        if not currentIdx == 0:
            currentStartPt = segment.start
            previousEndPt = segments[previousIdx].end

            if currentStartPt.isSame(previousEndPt):
                return True

        return False

    def fromSegmentGroup(self, operation, segmentGroup, *, protect_part=False,
                         direction=RoutingDirection.AUTO, radial_clearance=None,
                         return_to_clearance=False, contain_feeds=True, inside_access=False):
        """Route rapids outside containment and feed through approach/escape moves.

        Profile and roughing callers certify the added feeds against the part.
        Facing and parting may intentionally cut that region.
        Direction controls approach and retract moves, not the cutting segments.
        Auto prefers a cut-aligned entry and radial exit with axial fallback, and
        returns to the outside-stock corner between passes.
        Forced directions never fall back to another axis and reposition along
        their clearance plane, visiting the corner only at the start of the path.
        Local radial clearance uses a prepared radial repositioning plane between
        passes; the operation's final pass can return to the global clearance corner.
        Inside access uses the transformed containment boundary as the radial
        access lane for protected internal operations; their final radial pass
        can return axially along that lane to beyond the mouth.
        All feeds, including approach and withdrawal, stay inside tool-reference
        containment. A withdrawal becomes a rapid inside containment only when
        the path's own feeds have provably cleared its sweep. Other rapids may
        cross original stock outside containment; the user must evaluate
        remaining stock before machining. Protected routes still certify
        full-insert sweeps against the finished part.
        """

        if not isinstance(direction, RoutingDirection):
            raise ValueError("Direction must be a RoutingDirection enumeration member")
        if radial_clearance is not None and (
                direction != RoutingDirection.RADIAL or not protect_part
                or not math.isfinite(radial_clearance) or inside_access):
            raise ValueError("Local radial clearance requires protected external radial routing")
        if return_to_clearance and (direction != RoutingDirection.RADIAL
                                    or (radial_clearance is None and not inside_access)):
            raise ValueError("Returning to clearance requires local radial or inside access routing")
        if inside_access and not protect_part:
            raise ValueError("Inside access requires protected routing")
        if not contain_feeds:
            raise ValueError("Feed containment cannot be disabled")

        def get_pos(pnt):
            x = pnt.X
            z = pnt.Z

            return Point(x, z)

        def get_arc_type(bulge):
            if bulge > 0:
                arcType = 'G3'
            else:
                arcType = 'G2'

            return arcType

        segments = segmentGroup.getSegments()
        if not segments:
            return
        clearance = float(operation.clearance)
        if not math.isfinite(clearance) or clearance < 0:
            raise ValueError("Clearance must be finite and non-negative")
        clearance = max(clearance, 0.01)
        tool = operation.tool.get_segmentgroup()
        tool_bounds = tool.boundbox()
        part_bounds = operation.partSegmentGroup.boundbox()
        pass_bounds = segmentGroup.boundbox()
        limits = operation.containment
        if not (pass_bounds.XMin >= limits.XMin - 1e-5
                and pass_bounds.XMax <= limits.XMax + 1e-5
                and pass_bounds.ZMin >= limits.ZMin - 1e-5
                and pass_bounds.ZMax <= limits.ZMax + 1e-5):
            raise ValueError("Cutting path is outside containment")
        x_clear = max(operation.containment.XMax - tool_bounds.XMin,
                      part_bounds.XMax - tool_bounds.XMin, pass_bounds.XMax) + clearance
        z_clear = max(operation.containment.ZMax - tool_bounds.ZMin,
                      part_bounds.ZMax - tool_bounds.ZMin, pass_bounds.ZMax) + clearance
        if operation.stock is not None:
            actual = operation.stock
            x_clear = max(x_clear, actual.XMax - tool_bounds.XMin + clearance)
            z_clear = max(z_clear, actual.ZMax - tool_bounds.ZMin + clearance)
        if inside_access:
            x_clear = limits.XMax
        if not all(math.isfinite(value) for value in (x_clear, z_clear)):
            raise ValueError("Containment, stock and tool clearance coordinates must be finite")
        outside = Point(x_clear, z_clear)
        if radial_clearance is not None:
            if radial_clearance < operation.containment.XMax - tool_bounds.XMin + clearance:
                raise ValueError("Local radial clearance is inside the prepared stock clearance")
            x_clear = radial_clearance
        commands = []
        # kept local until routing succeeds, so a failed call leaves no cached stock behind
        outline, chord_error, uncut = self._uncut or uncut_stock(limits, tool, tool_bounds)
        if uncut is not None:
            uncut = uncut.copy()

        def cut(start, end):
            if uncut is not None:
                uncut.remove_feeds(outline, [(start.X, start.Z, end.X, end.Z)])

        def clear_of_uncut_stock(start, end):
            return uncut is not None and uncut.is_clear(outline, (start.X, start.Z, end.X, end.Z),
                                                    ENGAGEMENT_GAP, chord_error)

        def clears_containment(start, end):
            return (min(start.X, end.X) >= limits.XMax - 1e-5
                    or min(start.Z, end.Z) >= limits.ZMax - 1e-5
                    or max(start.Z, end.Z) <= limits.ZMin + 1e-5)

        def emit(movement, point, certified=False):
            previous = commands[-1] if commands else self.commands[-1]
            params = previous.getParams()
            if 'X' in params and 'Z' in params:
                start = Point(params['X'], params['Z'])
                if movement == 'G1':
                    for endpoint in (point, start):
                        if not (limits.XMin - 1e-5 <= endpoint.X <= limits.XMax + 1e-5
                                and limits.ZMin - 1e-5 <= endpoint.Z <= limits.ZMax + 1e-5):
                            raise ValueError("Feed move is outside containment")
                    cut(start, point)
                elif movement == 'G0':
                    if not (certified or clears_containment(start, point)):
                        raise ValueError("Rapid transfer crosses cutting containment")
                    clear_feed(start, point)
            commands.append(Command(movement, {'X': point.X, 'Z': point.Z, 'F': operation.hfeed}))

        def clear_feed(start, end):
            if protect_part:
                operation.partSegmentGroup.validateToolSweep(tool, start, end)

        def boundary_point(anchor, dx, dz):
            limits = operation.containment
            distances = []
            for value, delta, low, high in (
                    (anchor.X, dx, limits.XMin, limits.XMax),
                    (anchor.Z, dz, limits.ZMin, limits.ZMax)):
                if delta > 0:
                    distances.append((high - value) / delta)
                elif delta < 0:
                    distances.append((low - value) / delta)
            distance = max(0, min(distances)) if distances else 0
            return Point(anchor.X + distance * dx, anchor.Z + distance * dz)

        def approach(segment):
            target = segment.start
            previous = commands[-1] if commands else self.commands[-1]
            position = Point(previous.getParams()['X'], previous.getParams()['Z'])
            entry_x = operation.containment.XMax
            entry_z = operation.containment.ZMax
            entries = (Point(target.X, entry_z), Point(entry_x, target.Z))
            if segment.bulge == 0:
                aligned = boundary_point(target, target.X - segment.end.X,
                                         target.Z - segment.end.Z)
                entries = (aligned, *entries)
            if direction == RoutingDirection.RADIAL:
                entries = (Point(limits.XMax, target.Z),)
            elif direction == RoutingDirection.AXIAL:
                entries = (Point(target.X, limits.ZMax),)
            for entry in entries:
                try:
                    clear_feed(entry, target)
                except RuntimeError:
                    continue
                corners = (Point(entry.X, position.Z), Point(position.X, entry.Z))
                if direction == RoutingDirection.RADIAL:
                    corners = tuple(reversed(corners))
                for corner in corners:
                    if not (clears_containment(position, corner) and clears_containment(corner, entry)):
                        continue
                    try:
                        clear_feed(position, corner)
                        clear_feed(corner, entry)
                    except RuntimeError:
                        continue
                    break
                else:
                    continue
                emit('G0', corner)
                emit('G0', entry)
                emit('G1', target)
                return
            raise ValueError("Cannot approach containment without intersecting the part.")

        def retract(segment):
            origin = segment.end
            exit_x = operation.containment.XMax
            exit_z = operation.containment.ZMax
            exits = (Point(exit_x, origin.Z), Point(origin.X, exit_z))
            if direction == RoutingDirection.RADIAL:
                exits = (Point(limits.XMax, origin.Z),)
            elif direction == RoutingDirection.AXIAL:
                exits = (Point(origin.X, limits.ZMax),)
            for exit_point in exits:
                if direction == RoutingDirection.AUTO and segment.bulge == 0:
                    dx, dz = origin.X - segment.start.X, origin.Z - segment.start.Z
                    ex, ez = exit_point.X - origin.X, exit_point.Z - origin.Z
                    if (dx * ex + dz * ez < 0
                            and abs(dx * ez - dz * ex) <= 1e-6 * max(
                                1, math.hypot(dx, dz) * math.hypot(ex, ez))):
                        continue
                destination = (outside if direction == RoutingDirection.AUTO else
                               Point(x_clear, origin.Z) if direction == RoutingDirection.RADIAL else
                               Point(origin.X, z_clear))
                corners = (Point(destination.X, exit_point.Z), Point(exit_point.X, destination.Z))
                route = None
                try:
                    clear_feed(origin, exit_point)
                    for corner in corners:
                        if not (clears_containment(exit_point, corner)
                                and clears_containment(corner, destination)):
                            continue
                        try:
                            clear_feed(exit_point, corner)
                            clear_feed(corner, destination)
                        except RuntimeError:
                            continue
                        route = (corner, destination)
                        break
                except RuntimeError:
                    continue
                if route is None:
                    continue
                if clear_of_uncut_stock(origin, exit_point):
                    emit('G0', exit_point, certified=True)
                else:
                    emit('G1', exit_point)
                for point in route:
                    if point.isSame(exit_point):
                        continue
                    emit('G0', point)
                    exit_point = point
                return
            raise ValueError("Cannot retract from containment without intersecting the part.")

        # forced directions stay on their clearance plane, so the corner is only needed to enter the path
        if direction == RoutingDirection.AUTO or len(self.commands) == 1:
            emit('G0', outside)
        for index, seg in enumerate(segments):
            if index == 0 or not segments[index - 1].end.isSame(seg.start):
                if index:
                    retract(segments[index - 1])
                approach(seg)

            if seg.bulge == 0:
                pt = get_pos(seg.end)
                params = {'X': pt.X, 'Z': pt.Z, 'F': operation.hfeed}
                cmd = Command('G1', params)
                commands.append(cmd)
                cut(seg.start, seg.end)
            # handle arc segments
            if seg.bulge != 0:
                pt1 = get_pos(seg.start)
                pt2 = get_pos(seg.end)
                # set the arc direction
                arcType = get_arc_type(seg.bulge)

                # set the arc parameters
                cen = get_pos(seg.getCentrePoint()).sub(pt1)
                params = {'X': pt2.X, 'Z': pt2.Z, 'I': cen.X, 'K': cen.Z, 'F': operation.hfeed}
                cmd = Command(arcType, params)
                commands.append(cmd)

        retract(segments[-1])
        if return_to_clearance:
            # inside access retracts onto its lane, so only the axial leg out of the mouth remains
            for point in (Point(outside.X, segments[-1].end.Z), outside):
                if not point.isSame(Point(commands[-1].getParams()['X'], commands[-1].getParams()['Z'])):
                    emit('G0', point)
        self.commands.extend(commands)
        self._uncut = (outline, chord_error, uncut)
