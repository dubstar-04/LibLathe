#ifndef ReachableProfile_H
#define ReachableProfile_H

#include <tuple>
#include <utility>
#include <vector>

#include "point.h"

namespace liblathe
{

    // A sampled radial limit X(Z), strictly ordered from high Z to low Z //
    class ReachableProfile
    {
    public:
        using Interval = std::pair<double, double>;

        // Steps wider than offsetTolerance are treated as walls and widened to
        // their outer radius. Throws invalid_argument for fewer than two,
        // nonfinite or unordered samples.
        explicit ReachableProfile(const std::vector<Point> &samples);

        const std::vector<Point> &getSamples() const;
        // Dilate the profile by a circular stock allowance //
        ReachableProfile offset(double distance) const;
        // High-Z/low-Z intervals where the profile is at or inside radialLimit //
        std::vector<Interval> intervalsBelow(double radialLimit) const;
        // High-Z/low-Z intervals inside the half-open band (lowerLimit, upperLimit] //
        std::vector<Interval> intervalsBetween(double lowerLimit, double upperLimit) const;
        // Interpolate the radial limit at an in-range axial position //
        double valueAt(double axialPosition) const;
        // (Z, X, toward) at the foot of each abrupt wall, in sample order. A rise
        // along -Z is a wall on the -Z side (toward -1), a fall one on the +Z side (+1).
        std::vector<std::tuple<double, double, int>> walls() const;

    private:
        ReachableProfile(const std::vector<Point> &samples, bool conservative);
        // Radial change from sample index to the next, when it is steep enough to be a wall //
        static double wallStep(const std::vector<Point> &samples, size_t index);

        std::vector<Point> samples;
        std::vector<Point> ascending;
        std::vector<double> ascendingZ;
    };

}

#endif
