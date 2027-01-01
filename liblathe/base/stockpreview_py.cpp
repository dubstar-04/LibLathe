#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "boundbox.h"
#include "point.h"
#include "segment.h"
#include "stockpreview.h"

namespace py = pybind11;
using liblathe::BoundBox;
using liblathe::Point;
using liblathe::Segment;
using stock_preview::StockState;

static stock_preview::Polygon toPolygon(const std::vector<Point>& points)
{
     stock_preview::Polygon polygon;
     for (const Point& point : points) polygon.push_back({point.X, point.Z});
     return polygon;
}

static stock_preview::Edge toMove(const Segment& segment)
{
     if (segment.bulge != 0)
          throw std::invalid_argument("Stock preview moves must be straight feeds");
     return {{segment.start.X, segment.start.Z}, {segment.end.X, segment.end.Z}};
}

PYBIND11_MODULE(stockpreview, m)
{
     // Register the uncut stock model used to prove rapid withdrawals clear //
     m.doc() = "stockpreview Class";

     py::class_<StockState>(m, "StockPreview")
         .def(py::init([](const std::vector<Point>& outline) {
              return StockState(toPolygon(outline));
         }), py::arg("outline"), "Stock from a convex outline; raises ValueError otherwise.")
         .def(py::init([](const BoundBox& box) {
              return StockState({{box.XMin, box.ZMin}, {box.XMax, box.ZMin},
                                 {box.XMax, box.ZMax}, {box.XMin, box.ZMax}});
         }), py::arg("bounds"), "Rectangular stock filling the bounds.")
         .def("copy", [](const StockState& state) { return state; })
         .def("remove_feeds", [](StockState& state, const std::vector<Point>& tool,
                                 const std::vector<Segment>& moves) {
              const stock_preview::Polygon cutter = stock_preview::convex(toPolygon(tool));
              auto result = state;
              for (const Segment& segment : moves) {
                   const stock_preview::Edge move = toMove(segment);
                   result.sweep(cutter, move.start, move.end);
              }
              state = std::move(result);
         }, py::arg("tool"), py::arg("moves"),
            "Remove the material the convex tool sweeps along each straight move; "
            "all or nothing.")
         .def("polygons", [](const StockState& state) {
              std::vector<std::vector<std::pair<double, double>>> result;
              for (const auto& polygon : state.polygons()) {
                   std::vector<std::pair<double, double>> vertices;
                   for (auto point : polygon) vertices.emplace_back(point.x, point.z);
                   result.push_back(std::move(vertices));
              }
              return result;
         }, "Convex cells of remaining stock as double-precision (X, Z) tuples.")
         .def("edges", [](const StockState& state) {
              std::vector<std::array<double, 4>> result;
              for (auto edge : state.boundary())
                   result.push_back({edge.start.x, edge.start.z, edge.end.x, edge.end.z});
              return result;
         }, "Outer boundary of remaining stock as double-precision (X0, Z0, X1, Z1) tuples.")
         .def("is_clear", [](const StockState& state, const std::vector<Point>& tool,
                             const Segment& segment, double gap, double chord_error) {
              const stock_preview::Edge move = toMove(segment);
              return state.isClear(toPolygon(tool), move.start, move.end, gap, chord_error);
         }, py::arg("tool"), py::arg("move"), py::arg("gap"), py::arg("chord_error") = 0.0,
            "True when the tool, and the tool grown by gap, move without reaching new "
            "material and the grown tool ends clear of all material. chord_error grows "
            "both to cover a sampled outline. Non-convex tools raise ValueError.")
         .def_static("is_convex", [](const std::vector<Point>& outline) {
              try {
                   stock_preview::convex(toPolygon(outline));
                   return true;
              } catch (const std::invalid_argument&) {
                   return false;
              }
         }, py::arg("outline"), "True when the outline is a convex polygon the stock can sweep.")
         .def_property_readonly("area", &StockState::materialArea)
         .def_property_readonly("uncertain_retentions", &StockState::retainedUncertain);
}
