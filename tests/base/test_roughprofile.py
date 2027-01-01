import pytest

from liblathe.base.boundbox import BoundBox
from liblathe.base.point import Point
from liblathe.base.segment import Segment
from liblathe.base.segmentgroup import (
    SegmentGroup,
    rough_profile_from_samples,
    rough_profile_intervals_below,
    rough_profile_offset,
    rough_profile_value_at,
    rough_profile_walls,
)


def group(points):
    return SegmentGroup().fromPoints(points)


def group_points(profile):
    segments = profile.getSegments()
    return [segments[0].start, *(segment.end for segment in segments)]


def test_offset_samples_dilates_a_flat_profile_radially():
    profile = rough_profile_from_samples(group([
        Point(10, 0), Point(10, -1), Point(10, -2),
    ]))

    offset = rough_profile_offset(profile, 0.5)

    assert rough_profile_value_at(offset, 0) == pytest.approx(10.5)
    assert rough_profile_value_at(offset, -1) == pytest.approx(10.5)
    assert offset.getSegments()[0].start.Z == pytest.approx(0.5)
    assert offset.getSegments()[-1].end.Z == pytest.approx(-2.5)


def test_offset_samples_tracks_native_offset_within_profile_tolerance():
    part = group([
        Point(0, 0), Point(10, 0), Point(10, -5), Point(6, -5),
        Point(6, -11), Point(10, -11), Point(10, -18), Point(0, -18),
        Point(0, 0),
    ])
    tool = group([
        Point(0, 0), Point(0, 2), Point(2, 2), Point(2, 0), Point(0, 0),
    ])

    result = part.defeatureWithProfile(BoundBox(Point(0, 1), Point(12, -18)), tool, True)
    distance = 0.2
    offset = rough_profile_offset(result.profile, distance)
    native = result.contour.offset(distance)
    native_bounds = native.boundbox()
    x_start, x_end = native_bounds.XMax + 1, native_bounds.XMin - 1
    errors = []
    for sample in group_points(result.profile)[::15]:
        query = Segment(Point(x_start, sample.Z), Point(x_end, sample.Z))
        intersections = [
            point.X
            for edge in native.getSegments()
            for point in edge.intersect(query)
        ]
        if intersections:
            errors.append(abs(rough_profile_value_at(offset, sample.Z) - max(intersections)))
    assert len(errors) > 100
    assert max(errors) <= SegmentGroup.offsetTolerance + SegmentGroup.defeatureResolution


def test_intervals_below_finds_disjoint_groove_regions():
    profile = rough_profile_from_samples(group([
        Point(15, 0), Point(10, -1), Point(10, -2), Point(10, -3),
        Point(15, -4), Point(10, -5), Point(10, -6), Point(10, -7),
        Point(15, -8),
    ]))

    intervals = rough_profile_intervals_below(profile, 12)

    for actual, expected in zip(intervals, [(-1.6, -2.4), (-5.6, -6.4)]):
        assert actual == pytest.approx(expected)


def test_profile_queries_reject_invalid_inputs():
    samples = group([Point(10, 0), Point(10, -1)])
    profile = rough_profile_from_samples(samples)

    with pytest.raises(ValueError, match="strictly ordered"):
        rough_profile_from_samples(group([Point(10, -1), Point(10, 0)]))
    with pytest.raises(ValueError, match="non-negative"):
        rough_profile_offset(profile, float("nan"))
    assert rough_profile_value_at(profile, -0.5) == pytest.approx(10)
    with pytest.raises(ValueError, match="outside"):
        rough_profile_value_at(profile, 1)


def test_profile_requires_connected_lines():
    disconnected = SegmentGroup()
    disconnected.addSegment(Segment(Point(10, 0), Point(10, -1)))
    disconnected.addSegment(Segment(Point(10, -2), Point(10, -3)))
    with pytest.raises(ValueError, match="does not start at the end"):
        rough_profile_from_samples(disconnected)

    within_tolerance = SegmentGroup()
    within_tolerance.addSegment(Segment(Point(10, 0), Point(10, -1)))
    within_tolerance.addSegment(Segment(Point(10.00005, -1), Point(10, -2)))
    assert len(rough_profile_from_samples(within_tolerance).getSegments()) == 2

    arc = SegmentGroup()
    arc.addSegment(Segment(Point(10, 0), Point(10, -1), 0.5))
    with pytest.raises(ValueError, match="straight"):
        rough_profile_from_samples(arc)


def test_walls_reports_the_foot_of_each_groove_wall():
    # The input profile widens each wall outward, leaving the floor from Z -3 to -4.
    profile = rough_profile_from_samples(group([
        Point(15, 0), Point(15, -1), Point(10, -2), Point(10, -3),
        Point(10, -4), Point(10, -5), Point(15, -6), Point(15, -7),
    ]))

    assert rough_profile_walls(profile) == [(-3, 10, 1), (-4, 10, -1)]
