import math

import liblathe.op.base
from liblathe.op.base import Direction
from liblathe.base.point import Point
from liblathe.base.boundbox import BoundBox
from liblathe.base.segment import Segment
from liblathe.base.segmentgroup import SegmentGroup
from liblathe.gcode.path import RoutingDirection
from liblathe.base.reachableprofile import ReachableProfile

# Keeps the sampled tool-origin limit reachable from outside the part.
_PROFILE_CLEARANCE = 0.01
# Keeps moves beside a finished face above the sweep check's coordinate-scaled contact tolerance.
_FACE_CLEARANCE = 1e-4


class RoughOP(liblathe.op.base.BaseOP):

    def __init__(self):
        super().__init__()
        self.direction = Direction.NEGATIVE_Z

    def getParams(self):
        return {**super().getParams(), "direction": self.direction, "mode": self.mode}

    def generatePath(self):
        """Replace toolpaths on success; leave no published paths on failure."""
        self._begin_generation(pass_offset=True, allowance=True)
        if not isinstance(self.direction, Direction):
            raise ValueError("Rough direction must be a Direction enumeration member")
        tool_paths = []
        defeature_result = self._defeature_profile_with_samples(self.allow_grooving)
        roughing_contour = defeature_result.contour

        # internal segment group to check if intersects the part. use a small offset to reduce false positives
        try:
            internal_offset = roughing_contour.offset(-0.1)
        except RuntimeError as error:
            # a contour clipped to a sliver of the part has no interior; sweeps are still certified
            if not str(error).startswith("Offset produced"):
                raise
            internal_offset = SegmentGroup()

        # Keep the tool-origin limit reachable from outside the part and leave
        # the requested allowance using the sampled defeature profile.
        profile = ReachableProfile(defeature_result.samples).offset(_PROFILE_CLEARANCE + self.stock_to_leave)
        if self.direction == Direction.RADIAL:
            tool_paths = self._generate_radial_paths(profile, internal_offset)
        else:
            tool_paths = self._generate_axial_paths(profile, internal_offset)
        self.tool_paths = tool_paths

    def _generate_axial_paths(self, profile, internal_offset):
        x_min = self.containment.XMin
        x_max = self.containment.XMax
        z_min = self.containment.ZMin
        z_max = self.containment.ZMax
        limits = BoundBox(Point(x_min, z_min), Point(x_max, z_max))
        tool_paths = []
        # the defeature scan starts above the part only when the containment extends past it;
        # otherwise the first sample lies against the part and the band above it is not clear
        clear_above = self.partSegmentGroup.boundbox().ZMax < z_max
        first_z = min(profile.samples[0].Z, z_max)

        for x_pos in self._stations(x_min, x_max, self.pass_offset):
            segment_group = SegmentGroup()
            intervals = profile.intervals_below(x_pos)
            # extend only an interval open at the start; a deeper groove interval stays behind its shoulder
            if intervals and intervals[0][0] >= first_z - 1e-6:
                intervals[0] = (z_max, intervals[0][1])
            elif clear_above and first_z < z_max - 1e-6:
                intervals.insert(0, (z_max, first_z))

            for high_z, low_z in intervals:
                high_z = min(high_z, z_max)
                low_z = max(low_z, z_min)
                if high_z - low_z <= 1e-6:
                    continue

                if self.direction == Direction.NEGATIVE_Z:
                    start, end = Point(x_pos, high_z), Point(x_pos, low_z)
                    entry_is_contained = high_z < z_max - 1e-6
                    exit_is_contained = low_z > z_min + 1e-6
                    leadin_angle, leadout_angle = self.leadin_angle, self.leadout_angle
                else:
                    start, end = Point(x_pos, low_z), Point(x_pos, high_z)
                    entry_is_contained = low_z > z_min + 1e-6
                    exit_is_contained = high_z < z_max - 1e-6
                    leadin_angle, leadout_angle = self.leadout_angle, self.leadin_angle

                if entry_is_contained:
                    self._add_lead(segment_group, start, leadin_angle,
                                   limits, lead_in=True)
                segment_group.addSegment(Segment(start, end))
                if exit_is_contained:
                    self._add_lead(segment_group, end, leadout_angle, limits)

            if segment_group.count():
                if segment_group.intersectsGroup(internal_offset):
                    raise ValueError("Calculated roughing path intersects part")

                self.partSegmentGroup.validateToolSweeps(
                    self.tool.get_segmentgroup(),
                    [(segment.start, segment.end) for segment in segment_group.getSegments()])
                tool_paths.append(segment_group)

        return tool_paths

    def _generate_radial_paths(self, profile, internal_offset):
        """Step along -Z, cutting one full radial stroke toward the axis at each station."""
        tool = self.tool.get_segmentgroup()
        tool_bounds = tool.boundbox()
        tool_width = tool_bounds.ZLength()
        if tool_width <= 0:
            raise ValueError("Radial roughing requires a tool with positive axial width")

        # Containment limits the tool reference; the profile keeps the insert clear of the part.
        # Facing leaves room for the pull-off; grooving withdraws along the plunge.
        z_low = max(self.containment.ZMin, profile.samples[-1].Z)
        if self.containment.ZMax < z_low - 1e-6:
            raise ValueError("Radial roughing containment does not reach the reachable profile")
        rise = 0.0 if self.allow_grooving else self._pull_off_rise()
        # Keep the insert's width inside the containment wherever it could meet material.
        material = self.stock if self.stock is not None else self.partSegmentGroup.boundbox()
        insert_high = math.inf
        if material.ZMax > self.containment.ZMax + 1e-6:
            insert_high = self.containment.ZMax - tool_bounds.ZMax
        if material.ZMin < self.containment.ZMin - 1e-6:
            z_low = max(z_low, self.containment.ZMin - tool_bounds.ZMin)
        if insert_high < z_low - 1e-6:
            raise ValueError("Radial roughing containment is narrower than the insert")
        z_high = max(z_low, min(self.containment.ZMax - rise, insert_high))
        faces = [self._face_station(tool, z_pos, radial_limit, toward, z_high, z_low)
                 for z_pos, radial_limit, toward in self._radial_wall_stations(profile, z_high, z_low)]
        stations = self._radial_stations(z_high, z_low, faces, min(self.pass_offset, tool_width))

        x_min = self.containment.XMin
        x_max = self.containment.XMax
        first = profile.samples[0]
        tool_paths = []
        for z_pos, radial_limit in stations:
            if radial_limit is None:
                if z_pos > first.Z:
                    radial_limit = first.X
                else:
                    radial_limit = profile.value_at(z_pos)
            end_x = max(x_min, radial_limit)
            if end_x >= x_max - 1e-6:
                continue
            start = Point(x_max, z_pos)
            end = Point(end_x, z_pos)
            stroke = SegmentGroup()
            stroke.addSegment(Segment(start, end))
            self.partSegmentGroup.validateToolSweeps(tool, [(start, end)])
            if not self.allow_grooving:
                stroke.addSegment(Segment(end, self._radial_pull_off(end, tool, internal_offset)))
            if stroke.intersectsGroup(internal_offset):
                raise ValueError("Calculated roughing path intersects part")
            tool_paths.append(stroke)
        return tool_paths

    def _pull_off_rise(self):
        """Return the +Z component of the configured lead-out."""
        return max(0.0, Point(0, 0).project(self.leadout_angle, self.pass_offset).Z)

    def _radial_pull_off(self, end, tool, internal_offset):
        """Return a contained, collision-free facing pull-off point.

        Stations advance along -Z, so material on the +Z side is already cleared.
        Try the configured lead-out, then a pure +Z lift, shortening each until it fits.
        """
        limits = self.containment
        minimum = SegmentGroup.defeatureResolution
        for angle in (self.leadout_angle, 0.0):
            target = end.project(angle, self.pass_offset)
            if target.Z - end.Z <= 1e-9:
                continue
            fraction = min(1.0, (limits.ZMax - end.Z) / (target.Z - end.Z))
            if target.X > end.X:
                fraction = min(fraction, (limits.XMax - end.X) / (target.X - end.X))
            elif target.X < end.X:
                fraction = min(fraction, (limits.XMin - end.X) / (target.X - end.X))
            length = fraction * self.pass_offset
            while length >= minimum:
                candidate = end.project(angle, length)
                move = SegmentGroup()
                move.addSegment(Segment(end, candidate))
                if not move.intersectsGroup(internal_offset):
                    try:
                        self.partSegmentGroup.validateToolSweeps(tool, [(end, candidate)])
                    except RuntimeError:
                        pass
                    else:
                        return candidate
                length /= 2
        raise ValueError(
            "Cannot pull the tool off the radial roughing face at Z %.4f without "
            "leaving containment or colliding with the part" % end.Z)

    def _face_station(self, tool, z_pos, radial_limit, toward, z_high, z_low):
        """Move a wall station onto its face, leaving only the stock allowance.

        The sampled profile keeps a clearance and rounds walls outward, so its
        wall station stops short of the face it is meant to finish.
        """
        start = Point(self.containment.XMax, z_pos)
        end = Point(max(self.containment.XMin, radial_limit), z_pos)
        if end.X >= start.X - 1e-6:
            return z_pos, radial_limit
        reach = _PROFILE_CLEARANCE + self.stock_to_leave + 2 * SegmentGroup.defeatureResolution
        contact = self.partSegmentGroup.translateToContact(tool, start, end, Point(0, toward * reach))
        face = contact.Z - toward * (self.stock_to_leave + _FACE_CLEARANCE)
        if (face - z_pos) * toward <= 0:
            return z_pos, radial_limit
        return min(z_high, max(z_low, face)), radial_limit

    @classmethod
    def _radial_stations(cls, z_high, z_low, faces, max_step):
        """Space (Z, radial limit) stations evenly between the range ends and the faces.

        Anchors closer than the scan resolution are one cut; a face station wins
        because its radial limit reaches the face. A None limit follows the profile.
        """
        anchors = sorted([(z_high, None), (z_low, None), *faces], key=lambda anchor: -anchor[0])
        merged = []
        for z_pos, radial_limit in anchors:
            if merged and merged[-1][0] - z_pos < SegmentGroup.defeatureResolution:
                if radial_limit is None:
                    continue
                if merged[-1][1] is None:
                    merged[-1] = (z_pos, radial_limit)
                    continue
            merged.append((z_pos, radial_limit))
        stations = merged[:1]
        for (high, _), (low, radial_limit) in zip(merged, merged[1:]):
            stations.extend((z_pos, None) for z_pos in cls._stations_descending(high, low, max_step)[1:-1])
            stations.append((low, radial_limit))
        return stations

    @staticmethod
    def _radial_wall_stations(profile, z_high, z_low):
        """Return (Z, radial limit, toward wall) beside each abrupt wall in the reachable radius.

        Samples run along -Z, so a rise is a wall on the -Z side and a fall is a wall
        on the +Z side. Evenly spaced stations would otherwise stop short of either wall.
        """
        samples = profile.samples
        threshold = SegmentGroup.offsetTolerance
        stations = []
        for index, (current, following) in enumerate(zip(samples, samples[1:])):
            rising = following.X - current.X > threshold
            continued_rise = index > 0 and current.X - samples[index - 1].X > threshold
            if rising and not continued_rise and z_low <= current.Z <= z_high:
                stations.append((current.Z, current.X, -1))

            falling = current.X - following.X > threshold
            continued_fall = (index + 2 < len(samples)
                              and following.X - samples[index + 2].X > threshold)
            if falling and not continued_fall and z_low <= following.Z <= z_high:
                stations.append((following.Z, following.X, 1))
        return stations

    def generateGCode(self):
        if self.direction == Direction.RADIAL:
            return self._route_paths(self.tool_paths, direction=RoutingDirection.RADIAL,
                                     radial_clearance=self._grooving_clearance())
        return self._route_paths(reversed(self.tool_paths))
