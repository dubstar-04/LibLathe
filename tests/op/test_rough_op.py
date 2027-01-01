import unittest
import math
from unittest.mock import Mock

from liblathe.op.base import Direction
from liblathe.op.rough import RoughOP
from liblathe.gcode.command import Command
from liblathe.base.boundbox import BoundBox
from liblathe.base.point import Point
from liblathe.base.segment import Segment
from liblathe.base.segmentgroup import SegmentGroup, StockPreview
from liblathe.tool.tool import Tool, ToolSide


class test_RoughOP(unittest.TestCase):
    """Test for rough_op.py"""

    def setUp(self):

        # Define Part Geometry
        partSegments = []

        PartPt1 = Point(0, 10)
        PartPt2 = Point(5, -9)
        PartPt3 = Point(9.5, -15.85)
        PartPt4 = Point(5.4, -22)
        PartPt5 = Point(5.4, -40)
        PartPt6 = Point(13, -45)
        PartPt7 = Point(13, -48)
        PartPt8 = Point(0, -48)

        partSegments.append(Segment(PartPt1, PartPt2, 0.75))
        partSegments.append(Segment(PartPt2, PartPt3))
        partSegments.append(Segment(PartPt3, PartPt4))
        partSegments.append(Segment(PartPt4, PartPt5))
        partSegments.append(Segment(PartPt5, PartPt6))
        partSegments.append(Segment(PartPt6, PartPt7))
        partSegments.append(Segment(PartPt7, PartPt8))

        # Define containment bounds
        containmentPt1 = Point(0, 15)
        containmentPt2 = Point(25, -47.5)
        containment_bounds = BoundBox(containmentPt1, containmentPt2)

        # set feed rate to test
        self.hfeed = 10

        # Define Operations Properties
        params = {}
        params['allow_grooving'] = True
        params['pass_offset'] = 1
        params['finish_passes'] = 2
        params['stock_to_leave'] = 0
        params['hfeed'] = self.hfeed
        params['vfeed'] = 10

        self.op = RoughOP()
        self.op.setParams(params)
        self.op.add_containment(containment_bounds)
        self.op.addPartSegments(partSegments)
        tool = Tool()
        tool.set_tool_from_string('DCMT070204R')
        # tool.set_rotation(45)
        self.op.add_tool(tool)

    def test_shifted_tool_reference_uses_programmed_containment(self):
        for radial_shift, axial_shift in ((0, 0), (0.6, 0.8)):
            operation = RoughOP()
            operation.stock_to_leave = 0.5
            operation.add_containment(BoundBox(Point(radial_shift, -20 + axial_shift),
                                               Point(14 + radial_shift, 1 + axial_shift)))
            vertices = ((0, 0), (10, 0), (10, -20), (0, -20))
            operation.addPartSegments([
                Segment(Point(*start), Point(*end)) for start, end in zip(vertices, vertices[1:])])
            vertices = ((0, -1), (0, 1), (2, 1), (2, -1), (0, -1))
            tool = Tool()
            tool.set_tool_from_segments([
                Segment(Point(start[0] - radial_shift, start[1] - axial_shift),
                        Point(end[0] - radial_shift, end[1] - axial_shift))
                for start, end in zip(vertices, vertices[1:])])
            operation.add_tool(tool)
            operation.generatePath()
            bounds = [group.boundbox() for group in operation.tool_paths]
            self.assertTrue(bounds)
            for bound in bounds:
                self.assertGreaterEqual(bound.XMin, radial_shift - 1e-4)
                self.assertLessEqual(bound.XMax, 14 + radial_shift + 1e-4)
                self.assertGreaterEqual(bound.ZMin, -20 + axial_shift - 1e-4)
                self.assertLessEqual(bound.ZMax, 1 + axial_shift + 1e-4)

    def test_getGCode(self):
        """run the operation and evaluate the gcode"""
        gcode = self.op.getGCode()

        # check there is a return list
        self.assertTrue(len(gcode))

        # get the minimum z value
        min_z = 0

        for command in gcode:

            # print(command.get_movement(), command.getParams())

            # check the command is a liblathe.command.Command
            self.assertTrue(isinstance(command, Command))

            # check the command movement contains the a 'G'
            self.assertTrue(command.get_movement().startswith("G"))

            if command.get_movement() in ["G0", "G1", "G2", "G3"]:
                # rapids omit feed; cutting moves carry it
                feed_exists = "F" in command.getParams()
                self.assertEqual(feed_exists, command.get_movement() != "G0")

                # check the feed rate
                if feed_exists:
                    self.assertEqual(command.getParams()['F'], self.hfeed)

                # capture the min z value
                if "Z" in command.getParams():
                    min_z = min(command.getParams()['Z'], min_z)

        self.assertAlmostEqual(min_z, self.op.containment.ZMin, places=4)

    def test_roughing_reaches_inner_containment_radius(self):
        for radius in (0, 0.001, 0.5):
            with self.subTest(radius=radius):
                self.op.add_containment(BoundBox(Point(radius, -47.5), Point(25, 15)))
                self.op.generatePath()
                self.assertTrue(self.op.tool_paths)
                inner = self.op.tool_paths[0].getSegments()[0]
                self.assertAlmostEqual(inner.start.X, radius, places=6)
                self.assertAlmostEqual(inner.end.X, radius, places=6)
                self.assertGreater(inner.start.Z, inner.end.Z)
                self.op.partSegmentGroup.validateToolSweep(
                    self.op.tool.get_segmentgroup(), inner.start, inner.end)

    def test_axial_direction_controls_pass_orientation(self):
        for direction, sign in ((Direction.NEGATIVE_Z, -1),
                                (Direction.POSITIVE_Z, 1)):
            with self.subTest(direction=direction):
                self.op.direction = direction
                self.assertTrue(self.op.getGCode())
                first_pass = self.op.tool_paths[0]
                cut = next(
                    segment for segment in first_pass.getSegments()
                    if abs(segment.start.X - segment.end.X) < 1e-6
                    and abs(segment.start.Z - segment.end.Z) > 1e-6
                )
                self.assertGreater(sign * (cut.end.Z - cut.start.Z), 0)

    def test_radial_direction_plunges_full_strokes_into_grooves(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.RADIAL,
                             "allow_grooving": True, "pass_offset": 1.5})
        operation.add_containment(BoundBox(Point(0, -30), Point(18, 0)))
        vertices = [(0, 0), (15, 0), (15, -10), (10, -10), (10, -20),
                    (15, -20), (15, -30), (0, -30), (0, 0)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        tool = Tool()
        vertices = [(0, 0), (0, -2), (2, -2), (2, 0), (0, 0)]
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        commands = operation.getGCode()

        self.assertTrue(commands)
        strokes = [group.getSegments() for group in operation.tool_paths]
        self.assertTrue(all(len(segments) == 1 for segments in strokes))
        strokes = [segments[0] for segments in strokes]
        self.assertTrue(all(stroke.start.X == operation.containment.XMax
                            and stroke.start.X > stroke.end.X
                            and stroke.start.Z == stroke.end.Z for stroke in strokes))
        self.assertTrue(any(-20 < stroke.start.Z < -10 and stroke.end.X < 11
                            for stroke in strokes))
        stations = [stroke.start.Z for stroke in strokes]
        self.assertEqual(stations, sorted(stations, reverse=True))
        tool_width = tool.get_segmentgroup().boundbox().ZLength()
        groove_stations = [z for z in stations if -20 < z < -10]
        self.assertLessEqual(max(a - b for a, b in zip(groove_stations, groove_stations[1:])),
                             tool_width + 1e-5)

    def test_radial_direction_faces_stock_in_front_of_the_part(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.RADIAL, "pass_offset": 1.0})
        vertices = [(0, 0), (10, 0), (10, -30), (0, -30)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        operation.add_containment(BoundBox(Point(0, 0), Point(12, 5)))
        vertices = [(-2, 0), (0, 0), (0, 2), (-2, 2), (-2, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        self.assertTrue(operation.getGCode())

        strokes = [group.getSegments()[0] for group in operation.tool_paths]
        self.assertEqual([round(stroke.start.Z, 2) for stroke in strokes],
                         [4.29, 3.43, 2.58, 1.72, 0.86, 0.0])
        for stroke in strokes:
            self.assertAlmostEqual(stroke.start.X, 12, delta=1e-5)
            self.assertAlmostEqual(stroke.end.X, 2, delta=0.01)
        for group in operation.tool_paths:
            cut, lead_out = group.getSegments()
            self.assertGreater(lead_out.end.X, cut.end.X)
            self.assertGreater(lead_out.end.Z, cut.end.Z)
            self.assertLessEqual(lead_out.end.Z, operation.containment.ZMax + 1e-6)
        commands = operation.getGCode()
        feeds = [(command.getParams()["X"], command.getParams()["Z"])
                 for command in commands if command.get_movement() == "G1"]
        for group in operation.tool_paths:
            cut = group.getSegments()[0]
            withdrawal = feeds[feeds.index((cut.end.X, cut.end.Z)) + 2]
            self.assertGreater(withdrawal[1], cut.end.Z)

    def test_radial_facing_bounds_an_inward_pull_off_by_the_containment(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.RADIAL, "pass_offset": 1.0})
        operation.leadout_angle = math.pi / 4
        vertices = [(0, 0), (10, 0), (10, -30), (0, -30)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        operation.add_containment(BoundBox(Point(20, 0), Point(30, 5)))
        vertices = [(-2, 0), (0, 0), (0, 2), (-2, 2), (-2, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        self.assertTrue(operation.getGCode())

        for group in operation.tool_paths:
            self.assertGreaterEqual(group.boundbox().XMin, 20 - 1e-5)

    def test_radial_facing_falls_back_to_a_pure_axial_pull_off(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.RADIAL, "pass_offset": 1.0})
        vertices = [(0, 0), (10, 0), (10, -30), (0, -30)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        operation.add_containment(BoundBox(Point(0, 0), Point(12, 5)))
        vertices = [(-2, 0), (0, 0), (0, 2), (-2, 2), (-2, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        self.assertTrue(operation.getGCode())

        # A -Z lead-out never rises off the face, so only the +Z fallback can escape.
        operation.leadout_angle = math.pi
        end = operation.tool_paths[-1].getSegments()[0].end
        part = operation._defeature_profile_with_samples(False).contour.offset(-0.1)
        pull_off = operation._radial_pull_off(end, operation.tool.get_segmentgroup(), part)
        self.assertAlmostEqual(pull_off.X, end.X, delta=1e-5)
        self.assertGreater(pull_off.Z, end.Z)

    def test_radial_grooving_retracts_through_the_plunge_and_uses_local_clearance(self):
        for stock_radius, tool_x_shift in ((30, 0), (45, -0.6), (None, 0)):
            with self.subTest(stock_radius=stock_radius, tool_x_shift=tool_x_shift):
                operation = RoughOP()
                operation.setParams({"direction": Direction.RADIAL,
                                     "allow_grooving": True, "pass_offset": 2,
                                     "stock_to_leave": 0.25, "clearance": 1})
                operation.add_containment(BoundBox(Point(8, -20), Point(18, -8)))
                if stock_radius is not None:
                    operation.add_stock(BoundBox(Point(0, -40), Point(stock_radius, 0)))
                vertices = [(0, 0), (15, 0), (15, -10), (10, -10), (10, -20),
                            (15, -20), (15, -40), (0, -40)]
                operation.addPartSegments([Segment(Point(*a), Point(*b))
                                           for a, b in zip(vertices, vertices[1:])])
                tool_vertices = [(tool_x_shift, 0), (tool_x_shift, -2),
                                 (2 + tool_x_shift, -2), (2 + tool_x_shift, 0)]
                tool = Tool()
                tool.set_tool_from_segments([
                    Segment(Point(*a), Point(*b))
                    for a, b in zip(tool_vertices, tool_vertices[1:] + tool_vertices[:1])])
                operation.add_tool(tool)

                commands = operation.getGCode()
                moves = [command for command in commands if "X" in command.getParams()]
                local_x = operation.containment.XMax - tool_x_shift + operation.clearance
                global_x = max(stock_radius or 0, 18) - tool_x_shift + operation.clearance
                snapshot = StockPreview([(0, -40), (stock_radius or 30, -40),
                                         (stock_radius or 30, 0), (0, 0)])
                cut_indices = []
                for group in operation.tool_paths:
                    cut = group.getSegments()[0]
                    cut_index = next(
                        index for index, command in enumerate(moves)
                        if command.get_movement() == "G1"
                        and Point(command.getParams()["X"], command.getParams()["Z"]).isSame(cut.end))
                    cut_indices.append(cut_index)
                    withdrawal = moves[cut_index + 1].getParams()
                    self.assertEqual(moves[cut_index + 1].get_movement(), "G1")
                    self.assertAlmostEqual(withdrawal["Z"], cut.end.Z)
                    self.assertAlmostEqual(withdrawal["X"], operation.containment.XMax)
                    snapshot.remove_feeds(
                        tool_vertices, [(cut.start.X, cut.start.Z, cut.end.X, cut.end.Z)])
                    remaining = snapshot.area
                    snapshot.remove_feeds(
                        tool_vertices, [(cut.end.X, cut.end.Z, withdrawal["X"], withdrawal["Z"])])
                    self.assertAlmostEqual(snapshot.area, remaining, delta=1e-9)
                    # the final radial retract merges straight through local clearance
                    expected_x = global_x if group is operation.tool_paths[-1] else local_x
                    self.assertAlmostEqual(moves[cut_index + 2].getParams()["X"], expected_x, delta=1e-5)

                self.assertGreater(len(cut_indices), 2)
                axial_transfers = 0
                for previous, command in zip(
                        moves[cut_indices[0]:cut_indices[-1]],
                        moves[cut_indices[0] + 1:cut_indices[-1] + 1]):
                    start, end = previous.getParams(), command.getParams()
                    if abs(start["Z"] - end["Z"]) > 1e-6:
                        axial_transfers += 1
                        self.assertEqual(command.get_movement(), "G0")
                        self.assertAlmostEqual(start["X"], local_x, delta=1e-5)
                        self.assertAlmostEqual(end["X"], local_x, delta=1e-5)
                self.assertEqual(axial_transfers, len(cut_indices) - 1)
                self.assertAlmostEqual(moves[0].getParams()["X"], global_x, delta=1e-5)
                self.assertEqual(moves[-1].getParams(), moves[0].getParams())

    def test_radial_grooving_reaches_the_floor_against_both_groove_walls(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.RADIAL,
                             "allow_grooving": True, "pass_offset": 1})
        operation.add_containment(BoundBox(Point(0, 25), Point(30, 30)))
        vertices = [(0, 50), (30, 50), (30, 30), (25, 30), (25, 25),
                    (30, 25), (30, 0), (0, 0)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        # The insert extends +Z from its reference, so the +Z wall limits the last full-depth station.
        vertices = [(0, 0), (12, 0), (12, 2), (0, 2), (0, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        self.assertTrue(operation.getGCode())

        # Only the roughing allowance may remain beside each wall.
        floor_strokes = [group.getSegments()[0] for group in operation.tool_paths
                         if group.getSegments()[0].end.X < 25.05]
        self.assertAlmostEqual(min(stroke.end.Z for stroke in floor_strokes), 25, delta=0.05)
        self.assertAlmostEqual(max(stroke.end.Z for stroke in floor_strokes) + 2, 30, delta=0.05)

    def test_radial_insert_width_stays_inside_the_containment(self):
        vertices = [(0, -1), (4, -1), (4, -21), (3, -21), (3, -24),
                    (8.5, -24), (8.5, -30), (0, -30)]
        # The insert extends +Z from its reference.
        tool_vertices = [(0, 0), (12, 0), (12, 2), (0, 2), (0, 0)]

        def operation(front):
            op = RoughOP()
            op.setParams({"direction": Direction.RADIAL,
                          "allow_grooving": True, "pass_offset": 1.5})
            op.add_stock(BoundBox(Point(0, -35), Point(12.5, 0)))
            op.add_containment(BoundBox(Point(3, -24), Point(7.25, front)))
            op.addPartSegments([Segment(Point(*a), Point(*b))
                                for a, b in zip(vertices, vertices[1:])])
            tool = Tool()
            tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                         for a, b in zip(tool_vertices, tool_vertices[1:])])
            op.add_tool(tool)
            return op

        groove = operation(-21)
        self.assertTrue(groove.getGCode())
        strokes = [group.getSegments()[0] for group in groove.tool_paths]
        for stroke in strokes:
            self.assertLessEqual(stroke.start.Z + 2, -21 + 1e-6)
            self.assertGreaterEqual(stroke.start.Z, -24 - 1e-6)
        self.assertTrue(all(stroke.end.X < 3.05 for stroke in strokes))

        with self.assertRaisesRegex(ValueError, "narrower than the insert"):
            operation(-22.5).getGCode()

    def test_axial_band_shorter_than_pass_offset_is_still_cut(self):
        operation = RoughOP()
        operation.setParams({"pass_offset": 1.5})
        vertices = [(0, 0), (10, 0), (10, -20), (0, -20)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        operation.add_containment(BoundBox(Point(10, -10), Point(20, -9)))
        vertices = [(0, 0), (2, 0), (2, 1), (0, 1), (0, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        self.assertTrue(operation.getGCode())

        self.assertTrue(operation.tool_paths)
        for group in operation.tool_paths:
            self.assertAlmostEqual(group.boundbox().ZMin, -10, delta=1e-5)
            self.assertAlmostEqual(group.boundbox().ZMax, -9, delta=1e-5)

    def _chamfered_face_operation(self, direction, containment, stock_to_leave=0):
        operation = RoughOP()
        operation.setParams({"direction": direction, "pass_offset": 1,
                             "stock_to_leave": stock_to_leave})
        operation.add_containment(containment)
        vertices = [(0, 100), (20, 100), (30, 80), (30, 0), (0, 0)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        # 80 degree rhombic insert with its nose at the origin, as exported by FreeCAD
        insert = [(4.0132, 0.4249, 3.9223, 0.334, 0.364), (3.9223, 0.334, 0.1087, 0.0004, 0),
                  (0.1087, 0.0004, 0.0004, 0.1087, 0.4663), (0.0004, 0.1087, 0.334, 3.9223, 0),
                  (0.334, 3.9223, 0.4249, 4.0132, 0.364), (0.4249, 4.0132, 4.2385, 4.3469, 0),
                  (4.2385, 4.3469, 4.3469, 4.2385, 0.4663), (4.3469, 4.2385, 4.0132, 0.4249, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(x1, z1), Point(x2, z2), bulge)
                                     for x1, z1, x2, z2, bulge in insert])
        operation.add_tool(tool)
        return operation

    def test_radial_facing_entirely_in_front_of_the_part(self):
        operation = self._chamfered_face_operation(
            Direction.RADIAL, BoundBox(Point(0, 100), Point(50, 110)), stock_to_leave=0.25)

        self.assertTrue(operation.getGCode())

        self.assertTrue(operation.tool_paths)
        for group in operation.tool_paths:
            self.assertGreaterEqual(group.boundbox().ZMin, 100 - 1e-5)

    def test_axial_stations_inside_the_face_stay_clear_when_containment_ends_at_the_face(self):
        operation = self._chamfered_face_operation(
            Direction.NEGATIVE_Z, BoundBox(Point(0, -3), Point(50, 100)))

        self.assertTrue(operation.getGCode())

        self.assertTrue(operation.tool_paths)
        for group in operation.tool_paths:
            self.assertGreater(group.boundbox().XMin, 20)

    def test_axial_grooving_keeps_groove_passes_behind_the_shoulder(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.NEGATIVE_Z,
                             "allow_grooving": True, "pass_offset": 1})
        operation.add_containment(BoundBox(Point(20, 20), Point(35, 35)))
        vertices = [(0, 50), (30, 50), (30, 30), (25, 30), (25, 25),
                    (30, 25), (30, 0), (0, 0)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        vertices = [(0, 0), (2, 0), (2, 1), (0, 1), (0, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        self.assertTrue(operation.getGCode())

        groove = [group.boundbox() for group in operation.tool_paths
                  if group.boundbox().XMin < 30.5]
        self.assertTrue(groove)
        for bounds in groove:
            self.assertLess(bounds.ZMax, 30)
            self.assertAlmostEqual(bounds.ZMin, 25, delta=0.05)

    def test_radial_grooving_rejects_a_blocked_local_clearance_lane(self):
        operation = RoughOP()
        operation.setParams({"direction": Direction.RADIAL,
                             "allow_grooving": True, "pass_offset": 2, "clearance": 1})
        operation.add_containment(BoundBox(Point(0, -22), Point(18, -8)))
        operation.add_stock(BoundBox(Point(0, -40), Point(30, 0)))
        vertices = [(0, 0), (15, 0), (15, -10), (10, -10), (10, -14),
                    (25, -14), (25, -18), (10, -18), (10, -22), (15, -22),
                    (15, -40), (0, -40)]
        operation.addPartSegments([Segment(Point(*a), Point(*b))
                                   for a, b in zip(vertices, vertices[1:])])
        vertices = [(0, 0), (0, -2), (2, -2), (2, 0), (0, 0)]
        tool = Tool()
        tool.set_tool_from_segments([Segment(Point(*a), Point(*b))
                                     for a, b in zip(vertices, vertices[1:])])
        operation.add_tool(tool)

        with self.assertRaisesRegex(ValueError, "Cannot approach|Cannot retract"):
            operation.getGCode()
        self.assertEqual(operation.tool_paths, [])

    def test_stock_allowance_is_preserved_at_front_of_inner_passes(self):
        reference = self.op.partSegmentGroup.defeature(
            self.op.containment, self.op.tool.get_segmentgroup(), self.op.allow_grooving)
        ends = []
        for allowance in (0, 1):
            self.op.stock_to_leave = allowance
            self.op.generatePath()
            ends.append([group.getSegments()[0].end.Z for group in self.op.tool_paths[:2]])
            if allowance:
                for group in self.op.tool_paths:
                    end = group.getSegments()[0].end
                    if end.Z > self.op.containment.ZMin + 1e-4:
                        self.assertAlmostEqual(reference.sdv(end), allowance + 0.01, delta=0.05)
        for bare, remaining in zip(*ends):
            self.assertGreater(remaining - bare, 0.9)

    def test_leads_shorten_without_changing_direction(self):
        self.op.pass_offset = 2
        self.op.partSegmentGroup = Mock()
        limits = BoundBox(Point(0, 0), Point(10, 10))
        cases = (
            (Point(9.5, 5), math.pi * 1.5, False, 0.5),
            (Point(9.5, 5), math.pi * 1.5, True, 0.5),
            (Point(0.5, 5), math.pi * 0.5, False, 0.5),
            (Point(5, 9.5), 0, False, 0.5),
            (Point(5, 0.5), math.pi, False, 0.5),
            (Point(5, 9.5), math.pi * 1.75, False, math.sqrt(0.5)),
            (Point(10, 5), math.pi * 1.5, False, 0),
            (Point(5, 5), math.pi * 1.75, False, 2),
        )
        for anchor, angle, lead_in, length in cases:
            with self.subTest(anchor=anchor, angle=angle, lead_in=lead_in):
                group = SegmentGroup()
                self.op.partSegmentGroup.reset_mock()
                self.op._add_lead(group, anchor, angle, limits, lead_in=lead_in)
                if length == 0:
                    self.assertEqual(group.count(), 0)
                    self.op.partSegmentGroup.validateToolSweep.assert_not_called()
                    continue
                segment = group.getSegments()[0]
                self.assertAlmostEqual(segment.getLength(), length, places=4)
                fixed = segment.end if lead_in else segment.start
                free = segment.start if lead_in else segment.end
                self.assertTrue(fixed.isSame(anchor))
                original = anchor.project(angle, 2)
                cross = ((free.X - anchor.X) * (original.Z - anchor.Z)
                         - (free.Z - anchor.Z) * (original.X - anchor.X))
                self.assertAlmostEqual(cross, 0, places=4)
                self.op.partSegmentGroup.validateToolSweep.assert_called_once()

    def test_colliding_lead_is_rejected(self):
        self.op.partSegmentGroup = Mock()
        self.op.partSegmentGroup.validateToolSweep.side_effect = RuntimeError("collision")
        group = SegmentGroup()
        with self.assertRaisesRegex(RuntimeError, "collision"):
            self.op._add_lead(group, Point(5, 5), math.pi * 1.5,
                              BoundBox(Point(0, 0), Point(10, 10)))
        self.assertEqual(group.count(), 0)

    def test_generated_leads_fit_cutting_limits(self):
        self.op.generatePath()
        tool = self.op.tool.get_segmentgroup()
        leads = 0
        for group in self.op.tool_paths:
            for segment in group.getSegments():
                if abs(segment.start.X - segment.end.X) > 1e-5:
                    leads += 1
                    self.op.partSegmentGroup.validateToolSweep(tool, segment.start, segment.end)
                for point in (segment.start, segment.end):
                    self.assertGreaterEqual(point.X, self.op.containment.XMin - 1e-4)
                    self.assertLessEqual(point.X, self.op.containment.XMax + 1e-4)
                    self.assertGreaterEqual(point.Z, self.op.containment.ZMin - 1e-4)
                    self.assertLessEqual(point.Z, self.op.containment.ZMax + 1e-4)
        self.assertGreater(leads, 0)

    def test_tool_reference_stays_inside_containment(self):
        for sign in (1, -1):
            for origin in (0, -1, -2):
                with self.subTest(sign=sign, origin=origin):
                    operation = RoughOP()
                    operation.pass_offset = 1
                    operation.add_containment(BoundBox(Point(sign * 0.5, -20),
                                                       Point(sign * 14.2, 1)))
                    vertices = ((0, 0), (10, 0), (10, -20), (0, -20))
                    operation.addPartSegments([
                        Segment(Point(sign * a[0], a[1]), Point(sign * b[0], b[1]))
                        for a, b in zip(vertices, vertices[1:])])
                    vertices = ((0, origin), (0, origin + 2), (12, origin + 2),
                                (12, origin), (0, origin))
                    tool = Tool()
                    tool.set_tool_from_segments([
                        Segment(Point(sign * a[0], a[1]), Point(sign * b[0], b[1]))
                        for a, b in zip(vertices, vertices[1:])])
                    tool.side = ToolSide.NEAR if sign == 1 else ToolSide.FAR
                    operation.add_tool(tool)
                    commands = operation.getGCode()
                    self.assertTrue(commands)
                    self.assertTrue(operation.tool_paths)
                    for group in operation.tool_paths:
                        for segment in group.getSegments():
                            for point in (segment.start, segment.end):
                                self.assertGreaterEqual(sign * point.X, 0.5 - 1e-4)
                                self.assertLessEqual(sign * point.X, 14.2 + 1e-4)
                                self.assertGreaterEqual(point.Z, -20 - 1e-4)
                                self.assertLessEqual(point.Z, 1 + 1e-4)
                    moves = [c for c in commands if 'X' in c.getParams()]
                    for previous, current in zip(moves, moves[1:]):
                        if current.get_movement() == 'G1':
                            if sign * current.getParams()['X'] > 14.2 + 1e-4:
                                self.assertAlmostEqual(current.getParams()['Z'],
                                                       previous.getParams()['Z'])
                                continue
                            for command in (previous, current):
                                position = command.getParams()
                                self.assertGreaterEqual(sign * position['X'], 0.5 - 1e-4)
                                self.assertLessEqual(sign * position['X'], 14.2 + 1e-4)
                                self.assertGreaterEqual(position['Z'], -20 - 1e-4)
                                self.assertLessEqual(position['Z'], 1 + 1e-4)

    def test_containment_can_be_bigger_than_stock(self):
        self.op.add_stock(BoundBox(Point(0, -48), Point(20, 10)))
        self.op.add_containment(BoundBox(Point(0, -47.5), Point(25, 15)))
        commands = self.op.getGCode()
        moves = [c for c in commands if 'X' in c.getParams() and 'Z' in c.getParams()]
        feeds = 0
        for previous, current in zip(moves, moves[1:]):
            if current.get_movement() != 'G1':
                continue
            if current.getParams()['X'] > 25 + 1e-4:
                self.assertAlmostEqual(current.getParams()['Z'], previous.getParams()['Z'])
                continue
            feeds += 1
            for command in (previous, current):
                position = command.getParams()
                self.assertGreaterEqual(position['X'], -1e-4)
                self.assertLessEqual(position['X'], 25 + 1e-4)
                self.assertGreaterEqual(position['Z'], -47.5 - 1e-4)
                self.assertLessEqual(position['Z'], 15 + 1e-4)
        self.assertGreater(feeds, 0)
        self.assertTrue(any(c.get_movement() == 'G0' and c.getParams()['Z'] > 15
                            for c in moves))


if __name__ == '__main__':
    unittest.main()
