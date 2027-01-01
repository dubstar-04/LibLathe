#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "reachableprofile.h"

namespace py = pybind11;

PYBIND11_MODULE(reachableprofile, m)
{
     // Register the sampled radial limit used by roughing with Python //
     using namespace liblathe;

     m.doc() = "ReachableProfile Class";

     py::class_<ReachableProfile>(m, "ReachableProfile")
         .def(py::init<const std::vector<Point> &>(), py::arg("samples"))
         .def_property_readonly("samples", &ReachableProfile::getSamples)
         .def("offset", &ReachableProfile::offset, py::arg("distance"))
         .def("intervals_below", &ReachableProfile::intervalsBelow, py::arg("radial_limit"))
         .def("intervals_between", &ReachableProfile::intervalsBetween,
              py::arg("lower_limit"), py::arg("upper_limit"))
         .def("value_at", &ReachableProfile::valueAt, py::arg("axial_position"))
         .def("walls", &ReachableProfile::walls,
              "Return (Z, X, toward) at the foot of each abrupt wall, toward being the wall side along Z.");
}
