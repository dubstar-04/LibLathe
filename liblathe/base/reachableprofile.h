#ifndef ReachableProfile_H
#define ReachableProfile_H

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

    private:
        ReachableProfile(const std::vector<Point> &samples, bool conservative);

        std::vector<Point> samples;
        std::vector<Point> ascending;
        std::vector<double> ascendingZ;
    };

}

#endif
