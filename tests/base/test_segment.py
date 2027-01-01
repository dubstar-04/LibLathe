import math
import unittest

from liblathe.base.point import Point
from liblathe.base.segment import Segment
from liblathe.base.boundbox import BoundBox


class test_segment(unittest.TestCase):
    """
    Test for segment.py
    To be qualified using model_test_segment.fcstd
    """

    def setUp(self):

        self.Pt1 = Point(0, 10)
        self.Pt2 = Point(4.85643, -8.74157)
        self.Pt3 = Point(9.5, -15.85)
        self.Pt4 = Point(5.4, -22)
        self.Pt5 = Point(5.4, -30)
        self.Pt6 = Point(5.4, -35)

        self.lineSegment1MidPoint = Point(7.17821, -12.29579)

        # arc 1
        # radius: 10, CentrePt: 0, 0, direction: CW
        arc1_start_angle = 0
        arc1_end_angle = -150.94541
        self.arc1_angle = abs(arc1_end_angle - arc1_start_angle)
        self.arc1_bulge = math.tan(math.radians((self.arc1_angle) / 4))

        # arc 2
        # radius: 4.16, CentrePt: 6.54263, -26.00, direction: CCW
        arc2_start_angle = 15.94236
        arc2_end_angle = 164.05762
        self.arc2_angle = -abs(arc2_end_angle - arc2_start_angle)
        self.arc2_bulge = math.tan(math.radians((self.arc2_angle) / 4))

        # large arc
        # radius: 10, CentrePt: 4.85643,1.25843 , direction: CCW
        largeArc_start_angle = -90.00000
        largeArc_end_angle = 119.05460
        self.large_arc_angle = abs(largeArc_end_angle - largeArc_start_angle)
        self.large_arc_bulge = math.tan(math.radians((self.large_arc_angle) / 4))

        # partial arc
        # radius: 5.59017, CentrePt: 1.76777,4.69670 , direction: CCW
        partialArc_start_angle = -18.43495
        partialArc_end_angle = 108.43495
        self.partial_arc_angle = abs(partialArc_end_angle - partialArc_start_angle)
        self.partial_arc_bulge = math.tan(math.radians((self.partial_arc_angle) / 4))

        self.arcSegment1 = Segment(self.Pt1, self.Pt2, self.arc1_bulge)
        self.lineSegment1 = Segment(self.Pt2, self.Pt3)
        self.lineSegment2 = Segment(self.Pt3, self.Pt4)
        self.arcSegment2 = Segment(self.Pt4, self.Pt5, self.arc2_bulge)
        self.largeArcSegment = Segment(self.Pt1, self.Pt2, self.large_arc_bulge)
        self.partialArcSegment = Segment(self.Pt1, Point(7.07107, 2.92893), self.partial_arc_bulge)

        # interects line segment 1 at midpoint
        self.lineSegment1Intersect = Segment(Point(3.62400, -14.61757), Point(10.73243, -9.97400))
        # interects arc segment 1
        self.arcSegment1Intersect = Segment(Point(5, 0), Point(12, 0))
        # interects arc segment 2
        self.arcSegment2Intersect = Segment(Point(4.40000, -22.00000), Point(4.40000, -30.00000))

    def test_getAngle(self):
        angle = self.lineSegment1.getAngle()
        self.assertAlmostEqual(angle, math.pi, 5)

        arcAngle = self.arcSegment1.getAngle()
        self.assertAlmostEqual(arcAngle, math.radians(abs(self.arc1_angle)), 5)

    def test_setBulge(self):

        tempSegment = self.lineSegment1
        tempSegment.setBulge(-20)
        self.assertAlmostEqual(tempSegment.bulge, math.tan(-20 / 4), 5)

    def test_getCentrePoint(self):

        lineCentrePt = self.lineSegment1.getCentrePoint()
        centrePt = Point(7.18, -12.295)
        self.assertAlmostEqual(lineCentrePt.X, centrePt.X, 2)
        self.assertAlmostEqual(lineCentrePt.Z, centrePt.Z, 2)

        arcCentrePt = self.arcSegment1.getCentrePoint()
        centrePt = Point(0.0, 0.0)
        self.assertAlmostEqual(arcCentrePt.X, centrePt.X, 2)
        self.assertAlmostEqual(arcCentrePt.Z, centrePt.Z, 2)

        arc2CentrePt = self.arcSegment2.getCentrePoint()
        centrePt = Point(6.54, -26.00)
        self.assertAlmostEqual(arc2CentrePt.X, centrePt.X, 2)
        self.assertAlmostEqual(arc2CentrePt.Z, centrePt.Z, 2)

        largeArcCentrePt = self.largeArcSegment.getCentrePoint()
        centrePt = Point(4.85643, 1.25843)
        self.assertAlmostEqual(largeArcCentrePt.X, centrePt.X, 2)
        self.assertAlmostEqual(largeArcCentrePt.Z, centrePt.Z, 2)

        partialArcCentrePt = self.partialArcSegment.getCentrePoint()
        centrePt = Point(1.76777, 4.69670)
        self.assertAlmostEqual(partialArcCentrePt.X, centrePt.X, 2)
        self.assertAlmostEqual(partialArcCentrePt.Z, centrePt.Z, 2)

    def test_getRadius(self):

        lineRadius = self.lineSegment1.getRadius()
        self.assertEqual(lineRadius, 0)

        arcRadius = self.arcSegment1.getRadius()
        self.assertAlmostEqual(arcRadius, 10, 2)

        arcRadius = self.arcSegment2.getRadius()
        self.assertAlmostEqual(arcRadius, 4.16, 2)

        arcRadius = self.largeArcSegment.getRadius()
        self.assertAlmostEqual(arcRadius, 10, 2)

        arcRadius = self.partialArcSegment.getRadius()
        self.assertAlmostEqual(arcRadius, 5.59017, 2)

    def test_Boundbox(self):

        bb = self.arcSegment1.Boundbox()
        self.assertAlmostEqual(bb.XMin, 0, 2)
        self.assertAlmostEqual(bb.ZMin, -8.74157, 2)
        self.assertAlmostEqual(bb.XMax, 10, 2)
        self.assertAlmostEqual(bb.ZMax, 10, 2)

        bb = self.lineSegment1.Boundbox()
        self.assertAlmostEqual(bb.XMin, 4.85643, 2)
        self.assertAlmostEqual(bb.ZMin, -15.85, 2)
        self.assertAlmostEqual(bb.XMax, 9.5, 2)
        self.assertAlmostEqual(bb.ZMax, -8.74157, 2)

        bb = self.lineSegment2.Boundbox()
        self.assertAlmostEqual(bb.XMin, 5.4, 2)
        self.assertAlmostEqual(bb.ZMin, -22, 2)
        self.assertAlmostEqual(bb.XMax, 9.5, 2)
        self.assertAlmostEqual(bb.ZMax, -15.85, 2)

        bb = self.arcSegment2.Boundbox()
        self.assertAlmostEqual(bb.XMin, 2.38263, 2)
        self.assertAlmostEqual(bb.ZMin, -30, 2)
        self.assertAlmostEqual(bb.XMax, 5.4, 2)
        self.assertAlmostEqual(bb.ZMax, -22, 2)

        bb = self.largeArcSegment.Boundbox()
        self.assertAlmostEqual(bb.XMin, 0, 2)
        self.assertAlmostEqual(bb.ZMin, -8.74157, 2)
        self.assertAlmostEqual(bb.XMax, 14.8564, 2)
        self.assertAlmostEqual(bb.ZMax, 11.2584, 2)

        bb = self.partialArcSegment.Boundbox()
        self.assertAlmostEqual(bb.XMin, 0, 2)
        self.assertAlmostEqual(bb.ZMin, 2.92893, 2)
        self.assertAlmostEqual(bb.XMax, 7.35794, 2)
        self.assertAlmostEqual(bb.ZMax, 10.2869, 2)

    def test_getRotation(self):

        angle = self.lineSegment1.getRotation()
        self.assertAlmostEqual(angle, math.radians(213.15452), 2)

        angle = self.lineSegment2.getRotation()
        self.assertAlmostEqual(angle, math.radians(146.30993), 2)

    def test_getLength(self):

        length = self.lineSegment1.getLength()
        self.assertAlmostEqual(length, 8.49073, 5)

        arcSegmentLength = self.arcSegment1.getLength()
        self.assertAlmostEqual(arcSegmentLength, 19.36056, 5)

    def test_splitAtBox_lines(self):
        box = BoundBox(Point(0, 0), Point(10, 10))
        pieces = Segment(Point(0, -2), Point(0, 12)).splitAtBox(box)
        self.assertEqual([inside for _, inside in pieces], [False, True, False])
        self.assertTrue(pieces[1][0].start.isSame(Point(0, 0)))
        self.assertTrue(pieces[1][0].end.isSame(Point(0, 10)))
        # outside, and touching only a corner
        for segment in (Segment(Point(-1, 0), Point(-1, 10)), Segment(Point(-1, 1), Point(1, -1))):
            self.assertFalse(any(inside for _, inside in segment.splitAtBox(box)))

    def test_splitAtBox_arc(self):
        arc = Segment(Point(10, 0), Point(-10, 0), 1)
        pieces = arc.splitAtBox(BoundBox(Point(-5, -100), Point(5, 100)))
        self.assertEqual([inside for _, inside in pieces], [False, True, False])
        middle = pieces[1][0]
        self.assertAlmostEqual(middle.start.X, 5, 5)
        self.assertAlmostEqual(middle.end.X, -5, 5)
        self.assertAlmostEqual(abs(middle.start.Z), math.sqrt(75), 5)
        self.assertAlmostEqual(middle.bulge, math.tan(math.radians(15)), 5)
        self.assertTrue(pieces[0][0].start.isSame(arc.start))
        self.assertTrue(pieces[-1][0].end.isSame(arc.end))

    def test_isSame(self):
        lineComparison = self.lineSegment1.isSame(self.lineSegment1)
        self.assertTrue(lineComparison)

        arcComparison = self.arcSegment1.isSame(self.arcSegment1)
        self.assertTrue(arcComparison)

        lineArcComparison = self.lineSegment1.isSame(self.arcSegment1)
        self.assertFalse(lineArcComparison)

    def test_intersect(self):
        # Line Intersections
        # intersection: 1
        pts = self.lineSegment1.intersect(self.lineSegment1Intersect)
        pt = pts[0]
        self.assertTrue(len(pts) > 0)
        self.assertAlmostEqual(pt.X, self.lineSegment1MidPoint.X, 4)
        self.assertAlmostEqual(pt.Z, self.lineSegment1MidPoint.Z, 4)

        # intersection: 1 - extend
        pts = self.lineSegment2.intersect(self.lineSegment1Intersect, True)
        pt = pts[0]
        intersectExtend = Point(15.48867, -6.86699)
        self.assertTrue(len(pts) > 0)
        self.assertAlmostEqual(pt.X, intersectExtend.X, 4)
        self.assertAlmostEqual(pt.Z, intersectExtend.Z, 4)

        # no intersection
        pts = self.lineSegment2.intersect(self.lineSegment1Intersect, False)
        self.assertTrue(len(pts) == 0)

        # Arc Intersections
        # intersection: 1
        pts = self.arcSegment1.intersect(self.arcSegment1Intersect)
        pt = pts[0]
        self.assertTrue(len(pts) == 1)
        self.assertAlmostEqual(pt.X, 10, 4)
        self.assertAlmostEqual(pt.Z, 0, 4)

        # intersection 2
        pts = self.arcSegment2.intersect(self.arcSegment2Intersect)
        self.assertEqual(len(pts), 2)

        pt = pts[0]
        self.assertAlmostEqual(pt.X, 4.4, 4)
        self.assertAlmostEqual(pt.Z, -29.56578, 4)

        pt = pts[1]
        self.assertAlmostEqual(pt.X, 4.4, 4)
        self.assertAlmostEqual(pt.Z, -22.43422, 4)

        # intersection: 2 - extend
        pts = self.arcSegment1.intersect(self.arcSegment2Intersect, True)
        self.assertTrue(len(pts) == 2)

        pt = pts[0]
        self.assertAlmostEqual(pt.X, 4.4, 4)
        self.assertAlmostEqual(pt.Z, -8.97997, 4)

        pt = pts[1]
        self.assertAlmostEqual(pt.X, 4.4, 4)
        self.assertAlmostEqual(pt.Z, 8.97997, 4)

        # no intersection
        pts = self.arcSegment1.intersect(self.arcSegment2Intersect)
        self.assertTrue(len(pts) == 0)

    def test_intersect_arc_arc_extend(self):
        # quarter arcs on circles centred at (0, 0) and (6, 0), radius 5,
        # facing away from each other; the circles cross at (3, +/-4)
        quarter = math.tan(math.radians(90 / 4))
        arc1 = Segment(Point(-5, 0), Point(0, 5), quarter)
        arc2 = Segment(Point(11, 0), Point(6, 5), -quarter)

        self.assertEqual(len(arc1.intersect(arc2, False)), 0)

        pts = arc1.intersect(arc2, True)
        self.assertEqual(len(pts), 2)
        self.assertEqual(sorted((round(pt.X, 4), round(pt.Z, 4)) for pt in pts), [(3, -4), (3, 4)])

    def test_pointOnSegment(self):
        # Line Segments
        # mid point
        point = self.lineSegment1MidPoint
        on_seg = self.lineSegment1.pointOnSegment(point)
        self.assertTrue(on_seg)

        # start
        point = self.Pt2
        on_seg = self.lineSegment1.pointOnSegment(point)
        self.assertTrue(on_seg)

        # end
        point = self.Pt3
        on_seg = self.lineSegment1.pointOnSegment(point)
        self.assertTrue(on_seg)

        # offline
        point = self.Pt1
        on_seg = self.lineSegment1.pointOnSegment(point)
        self.assertFalse(on_seg)

        # Arc Segments
        # center point
        point = Point()
        on_seg = self.arcSegment1.pointOnSegment(point)
        self.assertFalse(on_seg)

        # start point
        point = self.Pt1
        on_seg = self.arcSegment1.pointOnSegment(point)
        self.assertTrue(on_seg)

        # end point
        point = self.Pt2
        on_seg = self.arcSegment1.pointOnSegment(point)
        self.assertTrue(on_seg)

        # Arc segment 2
        point = Point(4.4, -29.5658)
        on_seg = self.arcSegment2.pointOnSegment(point)
        self.assertTrue(on_seg)

        point = Point(4.4, -22.4342)
        on_seg = self.arcSegment2.pointOnSegment(point)
        self.assertTrue(on_seg)

    def test_distanceToPoint(self):

        point = Point(10.73243, -9.97400)
        dist = self.lineSegment1.distanceToPoint(point)
        self.assertAlmostEqual(dist, 4.24536, 4)

        dist = self.arcSegment1.distanceToPoint(point)
        self.assertAlmostEqual(dist, 4.65147, 4)

    def assert_closest_point(self, segment, query, expected, distance):
        closest = segment.closestPoint(query)
        actual_distance = segment.distanceToPoint(query)
        self.assertTrue(math.isfinite(closest.X) and math.isfinite(closest.Z))
        self.assertTrue(math.isfinite(actual_distance))
        self.assertAlmostEqual(closest.X, expected.X, delta=2e-6)
        self.assertAlmostEqual(closest.Z, expected.Z, delta=2e-6)
        self.assertAlmostEqual(actual_distance, distance, delta=2e-6)
        self.assertAlmostEqual(actual_distance, query.distanceTo(closest), delta=2e-6)

    def test_finite_semicircle_closest_point(self):
        for bulge in (1, -1):
            for reverse in (False, True):
                start, end = Point(0, 0), Point(2, 0)
                if reverse:
                    start, end = end, start
                arc = Segment(start, end, -bulge if reverse else bulge)
                for query, expected, distance in (
                    (Point(1, bulge), Point(1, bulge), 0),
                    (Point(1, 2 * bulge), Point(1, bulge), 1),
                    (Point(1, 0.5 * bulge), Point(1, bulge), 0.5),
                    (Point(-1, -bulge), Point(0, 0), math.sqrt(2)),
                    (Point(3, -bulge), Point(2, 0), math.sqrt(2)),
                    (Point(1, -bulge), start, math.sqrt(2)),
                    (Point(1, 0), start, 1),
                    (start, start, 0),
                    (end, end, 0),
                ):
                    with self.subTest(bulge=bulge, reverse=reverse,
                                      query=(query.X, query.Z)):
                        self.assert_closest_point(arc, query, expected, distance)

    def test_arc_sweep_matches_dense_sampling(self):
        for radius in (0.001, 1, 100):
            for start_degrees, sweep_degrees in (
                (170, 40), (10, -40), (170, 270), (10, -270),
            ):
                start_angle = math.radians(start_degrees)
                sweep = math.radians(sweep_degrees)

                def on_circle(angle):
                    return Point(radius * math.cos(angle),
                                 radius * math.sin(angle))

                start = on_circle(start_angle)
                end = on_circle(start_angle + sweep)
                arc = Segment(start, end, -math.tan(sweep / 4))
                samples = [on_circle(start_angle + sweep * i / 4096)
                           for i in range(4097)]
                tolerance = max(2e-6, radius * 2e-6)
                for angle_degrees in range(-180, 180, 15):
                    angle = math.radians(angle_degrees)
                    for scale in (0.5, 1, 2):
                        query = Point(scale * radius * math.cos(angle),
                                      scale * radius * math.sin(angle))
                        with self.subTest(radius=radius, start=start_degrees,
                                          sweep=sweep_degrees,
                                          angle=angle_degrees, scale=scale):
                            closest = arc.closestPoint(query)
                            distance = arc.distanceToPoint(query)
                            self.assertTrue(math.isfinite(distance))
                            self.assertAlmostEqual(
                                distance, query.distanceTo(closest),
                                delta=tolerance)
                            progress = ((angle - start_angle) * (1 if sweep > 0 else -1)) % math.tau
                            if progress <= abs(sweep):
                                expected = on_circle(angle)
                            else:
                                expected = min((start, end),
                                               key=query.distanceTo)
                            self.assertAlmostEqual(closest.X, expected.X,
                                                   delta=tolerance)
                            self.assertAlmostEqual(closest.Z, expected.Z,
                                                   delta=tolerance)
                            sampled_distance = min(query.distanceTo(p)
                                                   for p in samples)
                            # Sampling can overestimate by at most one arc step.
                            self.assertLessEqual(distance,
                                                 sampled_distance + tolerance)
                            self.assertLessEqual(sampled_distance - distance,
                                                 radius * abs(sweep) / 4096 + tolerance)

    def test_line_closest_point_endpoints_and_degenerate_segments(self):
        line = Segment(Point(1, 2), Point(4, 2))
        for query, expected, distance in (
            (Point(1, 2), Point(1, 2), 0),
            (Point(4, 2), Point(4, 2), 0),
            (Point(1, 3), Point(1, 2), 1),
            (Point(0, 2), Point(1, 2), 1),
            (Point(5, 2), Point(4, 2), 1),
            (Point(2, 3), Point(2, 2), 1),
        ):
            with self.subTest(query=(query.X, query.Z)):
                self.assert_closest_point(line, query, expected, distance)
        for bulge in (0, 1, -1):
            with self.subTest(bulge=bulge):
                self.assert_closest_point(
                    Segment(Point(1, 2), Point(1, 2), bulge),
                    Point(4, 6), Point(1, 2), 5)

    def test_closestPoint(self):

        # closest start segment
        point = Point(3, -7.5)
        closest = self.lineSegment1.closestPoint(point)
        self.assertAlmostEqual(closest.X, self.lineSegment1.start.X, 4)
        self.assertAlmostEqual(closest.Z, self.lineSegment1.start.Z, 4)

        # closest mid segment
        point = self.lineSegment1Intersect.start
        closest = self.lineSegment1.closestPoint(point)
        self.assertAlmostEqual(closest.X, self.lineSegment1MidPoint.X, 4)
        self.assertAlmostEqual(closest.Z, self.lineSegment1MidPoint.Z, 4)

        # closest end segment
        point = self.lineSegment2.getCentrePoint()
        closest = self.lineSegment1.closestPoint(point)
        self.assertAlmostEqual(closest.X, self.lineSegment1.end.X, 4)
        self.assertAlmostEqual(closest.Z, self.lineSegment1.end.Z, 4)


if __name__ == '__main__':
    unittest.main()
