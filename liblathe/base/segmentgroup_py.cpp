#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "segmentgroup.h"
#include "stockstate.h"

namespace py = pybind11;

using Vertices = std::vector<std::pair<double, double>>;

static stock_preview::Polygon toPolygon(const Vertices& vertices)
{
     stock_preview::Polygon polygon;
     for (auto vertex : vertices) polygon.push_back({vertex.first, vertex.second});
     return polygon;
}

PYBIND11_MODULE(segmentgroup, m)
{
     // Register segment-group editing, offset and boundary-query operations with Python //
     using namespace liblathe;

     // optional module docstring
     m.doc() = "segmentgroup Class";

     py::class_<stock_preview::StockState>(m, "StockPreview")
         .def(py::init([](const Vertices& vertices) {
              return stock_preview::StockState(toPolygon(vertices));
         }))
         .def("copy", [](const stock_preview::StockState& state) { return state; })
         .def("remove_feeds", [](stock_preview::StockState& state,
                                const Vertices& vertices,
                                const std::vector<std::array<double, 4>>& moves) {
              const stock_preview::Polygon tool = stock_preview::convex(toPolygon(vertices));
              auto result = state;
              for (auto move : moves)
                   result.sweep(tool, {move[0], move[1]}, {move[2], move[3]});
              state = std::move(result);
         })
         .def("polygons", [](const stock_preview::StockState& state) {
              std::vector<std::vector<std::pair<double, double>>> result;
              for (const auto& polygon : state.polygons()) {
                   std::vector<std::pair<double, double>> vertices;
                   for (auto point : polygon) vertices.emplace_back(point.x, point.z);
                   result.push_back(std::move(vertices));
              }
              return result;
         })
         .def("edges", [](const stock_preview::StockState& state) {
              std::vector<std::array<double, 4>> result;
              for (auto edge : state.boundary())
                   result.push_back({edge.start.x, edge.start.z, edge.end.x, edge.end.z});
              return result;
         })
         .def("is_clear", [](const stock_preview::StockState& state, const Vertices& vertices,
                             const std::array<double, 4>& move, double gap, double chord_error) {
              return state.isClear(toPolygon(vertices), {move[0], move[1]}, {move[2], move[3]},
                                   gap, chord_error);
         }, py::arg("tool"), py::arg("move"), py::arg("gap"), py::arg("chord_error") = 0.0,
            "True when the tool, and the tool grown by gap, move without reaching new "
            "material and the grown tool ends clear of all material. chord_error grows "
            "both to cover a sampled outline. Non-convex tools raise ValueError.")
         .def_static("is_convex", [](const Vertices& vertices) {
              try {
                   stock_preview::convex(toPolygon(vertices));
                   return true;
              } catch (const std::invalid_argument&) {
                   return false;
              }
         }, "True when the vertices form a convex polygon the stock can sweep.")
         .def_property_readonly("area", &stock_preview::StockState::materialArea)
         .def_property_readonly("uncertain_retentions", &stock_preview::StockState::retainedUncertain);

         py::class_<DefeatureResult>(m, "DefeatureResult")
             .def_readonly("contour", &DefeatureResult::contour,
                          "Collision-free simplified contour with certified connectors.")
             .def_readonly("samples", &DefeatureResult::samples,
                          "Accepted radial scan origins before connector construction and simplification.");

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
         .def("defeatureWithSamples", &SegmentGroup::defeatureWithSamples,
              "Return the defeatured contour and accepted radial scan origins.")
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
}
