#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "segmentgroup.h"
#include "roughprofile.h"

namespace py = pybind11;

PYBIND11_MODULE(segmentgroup, m)
{
     // Register segment-group editing, offset and boundary-query operations with Python //
     using namespace liblathe;

     // optional module docstring
     m.doc() = "segmentgroup Class";

         py::class_<DefeatureResult>(m, "DefeatureResult")
             .def_readonly("contour", &DefeatureResult::contour,
                          "Collision-free simplified contour with certified connectors.")
             .def_readonly("profile", &DefeatureResult::profile,
                          "Conservative monotone roughing envelope as a lines-only SegmentGroup.");

     // bindings to segmentgroup class
     py::class_<SegmentGroup>(m, "SegmentGroup")
         .def(py::init<>())
         .def_property_readonly_static("defeatureResolution", [](py::object) {
              return SegmentGroup::defeatureResolution;
         })
         .def_property_readonly_static("offsetTolerance", [](py::object) {
              return SegmentGroup::offsetTolerance;
         })
         .def("addSegment", &SegmentGroup::addSegment)
         .def("insertSegment", &SegmentGroup::insertSegment)
         .def("getSegments", &SegmentGroup::getSegments)
         .def("sampleOutline", [](SegmentGroup& group, double maxAngle) {
              double sagitta = 0;
              auto points = group.sampleOutline(maxAngle, sagitta);
              return py::make_tuple(points, sagitta);
         }, py::arg("maxAngle"),
            "Return (points, sagitta): segment start points with arcs split into equal "
            "chords no wider than maxAngle radians, and the largest chord error.")
         .def("reversed", &SegmentGroup::reversed,
              "Return an independent group with reversed segment order, endpoints and arc bulges.")
         .def("reflectX", &SegmentGroup::reflectX, py::arg("radius") = 0,
              "Return an independent group mapped by X = radius - X, reversing arc bulges.")
         .def("extend", &SegmentGroup::extend)
         .def("count", &SegmentGroup::count)
         .def("boundbox", &SegmentGroup::boundbox)
         .def("getRadialContactPoint", &SegmentGroup::getRadialContactPoint,
              "Return the axial midpoint of the radially innermost edge, including arc extrema.")
         .def("intersectsGroup", &SegmentGroup::intersectsGroup)
         .def("offset", &SegmentGroup::offset,
              py::arg("step_over"), py::arg("extend_start") = false,
              "Extract an offset polyline with raw and simplified chord errors "
              "bounded by 0.05 model units in the closed signed-distance field. "
              "Optionally retain the contour beyond the profile's starting Z. "
              "Raises RuntimeError for detected zero-width branches, uncertifiable "
              "chords or fewer than two contour points. Does not guarantee completeness.")
         .def("defeature", &SegmentGroup::defeature)
         .def("defeatureWithProfile", &SegmentGroup::defeatureWithProfile,
              "Return the defeatured contour and conservative roughing envelope.")
         .def("validateToolSweep", &SegmentGroup::validateToolSweep,
              "Certify full-insert clearance throughout a straight translation. "
              "Raise RuntimeError for collisions or uncertifiable sweeps.")
         .def("validateToolSweeps", &SegmentGroup::validateToolSweeps,
              "Certify ordered (start, end) translations using one part/tool snapshot. "
              "Raise on the first collision or uncertifiable sweep; an empty list is a no-op.")
         .def("translateToContact", &SegmentGroup::translateToContact,
              py::arg("tool"), py::arg("start"), py::arg("end"), py::arg("offset"),
              "Return the start of the furthest certified translation of a clear "
              "(start, end) sweep along offset, up to the full offset. "
              "Raise RuntimeError when the untranslated sweep is not clear.")
         .def("validate", &SegmentGroup::validate)
         .def("fromPoints", &SegmentGroup::fromPoints)
         .def("reduce", &SegmentGroup::reduce)
         .def("sdv", &SegmentGroup::sdv,
              "Signed distance to the profile and its axis closure: negative inside, "
              "zero on the boundary, positive outside. Empty geometry and nonfinite "
              "query points raise ValueError.")
         .def("isInside", &SegmentGroup::isInside,
              "Classify a point against the profile closed along the axis. "
              "Closed profiles add no edges; endpoints at the same Z close directly. "
              "Boundary points count as inside; empty geometry raises ValueError.");

     m.def("rough_profile_from_samples", &roughprofile::fromSamples, py::arg("samples"),
           "Widen abrupt radial walls in a strictly descending, lines-only sampled SegmentGroup.");
     m.def("rough_profile_offset", &roughprofile::offset, py::arg("profile"), py::arg("distance"));
     m.def("rough_profile_intervals_below", &roughprofile::intervalsBelow,
           py::arg("profile"), py::arg("radial_limit"));
     m.def("rough_profile_value_at", &roughprofile::valueAt,
           py::arg("profile"), py::arg("axial_position"));
     m.def("rough_profile_walls", &roughprofile::walls, py::arg("profile"));
}
