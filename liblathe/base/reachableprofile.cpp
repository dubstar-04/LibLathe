#include <algorithm>
#include <cmath>
#include <functional>
#include <limits>
#include <stdexcept>

#include "reachableprofile.h"
#include "segmentgroup.h"

namespace liblathe
{

    namespace
    {
        constexpr double profileEpsilon = 1e-6;
        constexpr double sampledWallThreshold = SegmentGroup::offsetTolerance;
        constexpr double defeatureResolution = SegmentGroup::defeatureResolution;
    }

    ReachableProfile::ReachableProfile(const std::vector<Point> &samples)
        : ReachableProfile(samples, true)
    {
    }

    ReachableProfile::ReachableProfile(const std::vector<Point> &source, bool conservative)
    {
        // Validate the samples and, when conservative, widen abrupt walls to their outer radius //
        if (source.size() < 2)
            throw std::invalid_argument("A reachable profile requires at least two samples");
        for (const Point &point : source)
            if (!std::isfinite(point.X) || !std::isfinite(point.Z))
                throw std::invalid_argument("Profile samples must be finite");
        for (size_t index = 0; index + 1 < source.size(); ++index)
            if (source[index].Z <= source[index + 1].Z)
                throw std::invalid_argument("Profile samples must be strictly ordered from high Z to low Z");

        std::vector<double> radial;
        radial.reserve(source.size());
        for (const Point &point : source)
            radial.push_back(point.X);
        if (conservative)
        {
            for (size_t index = 0; index + 1 < source.size(); ++index)
            {
                const double first = source[index].X;
                const double second = source[index + 1].X;
                if (std::abs(first - second) > sampledWallThreshold)
                {
                    const double outer = std::max(first, second);
                    radial[index] = std::max(radial[index], outer);
                    radial[index + 1] = std::max(radial[index + 1], outer);
                }
            }
        }

        this->samples.reserve(source.size());
        for (size_t index = 0; index < source.size(); ++index)
            this->samples.emplace_back(radial[index], source[index].Z);
        this->ascending.assign(this->samples.rbegin(), this->samples.rend());
        for (const Point &point : this->ascending)
            this->ascendingZ.push_back(point.Z);
    }

    const std::vector<Point> &ReachableProfile::getSamples() const
    {
        return this->samples;
    }

    ReachableProfile ReachableProfile::offset(double distance) const
    {
        // Take, at each target Z, the furthest point of the circles swept along the profile //
        if (!std::isfinite(distance) || distance < 0)
            throw std::invalid_argument("Profile offset must be finite and non-negative");

        std::vector<double> targetZs;
        for (const Point &point : this->samples)
            targetZs.push_back(point.Z);
        if (distance != 0)
        {
            const int extensionSteps = std::max(
                1, int(std::ceil(std::sqrt(distance / (2 * defeatureResolution)))));
            const double step = distance / extensionSteps;
            for (int index = 1; index <= extensionSteps; ++index)
            {
                targetZs.push_back(this->samples.front().Z + step * index);
                targetZs.push_back(this->samples.back().Z - step * index);
            }
        }
        std::sort(targetZs.begin(), targetZs.end(), std::greater<double>());
        targetZs.erase(std::unique(targetZs.begin(), targetZs.end()), targetZs.end());

        const long lastSpan = long(this->ascending.size()) - 2;
        std::vector<Point> offset;
        offset.reserve(targetZs.size());
        for (const double targetZ : targetZs)
        {
            const long first = std::max(
                0L, long(std::lower_bound(this->ascendingZ.begin(), this->ascendingZ.end(), targetZ - distance) -
                         this->ascendingZ.begin()) - 1);
            const long last = std::min(
                lastSpan, long(std::upper_bound(this->ascendingZ.begin(), this->ascendingZ.end(), targetZ + distance) -
                               this->ascendingZ.begin()) - 1);
            double maximumX = -std::numeric_limits<double>::infinity();
            for (long index = first; index <= last; ++index)
            {
                const double startX = this->ascending[index].X;
                const double startZ = this->ascending[index].Z;
                const double endX = this->ascending[index + 1].X;
                const double endZ = this->ascending[index + 1].Z;
                const double slope = (endX - startX) / (endZ - startZ);
                const double optimumZ = targetZ + slope * distance / std::hypot(1.0, slope);
                const double lowerZ = std::max(startZ, targetZ - distance);
                const double upperZ = std::min(endZ, targetZ + distance);
                if (lowerZ > upperZ)
                    continue;
                const double sourceZ = std::min(upperZ, std::max(lowerZ, optimumZ));
                const double axialDelta = targetZ - sourceZ;
                const double sourceX = startX + slope * (sourceZ - startZ);
                const double candidateX = sourceX + std::sqrt(
                                                        std::max(0.0, distance * distance - axialDelta * axialDelta));
                maximumX = std::max(maximumX, candidateX);
            }
            if (!std::isfinite(maximumX))
                throw std::invalid_argument("Profile offset could not be calculated");
            offset.emplace_back(maximumX, targetZ);
        }
        return ReachableProfile(offset, false);
    }

    std::vector<ReachableProfile::Interval> ReachableProfile::intervalsBelow(double radialLimit) const
    {
        if (!std::isfinite(radialLimit))
            throw std::invalid_argument("Radial limit must be finite");

        std::vector<Interval> intervals;
        bool active = this->samples.front().X <= radialLimit + profileEpsilon;
        double startZ = this->samples.front().Z;
        for (size_t index = 0; index + 1 < this->samples.size(); ++index)
        {
            const double firstX = this->samples[index].X;
            const double firstZ = this->samples[index].Z;
            const double secondX = this->samples[index + 1].X;
            const double secondZ = this->samples[index + 1].Z;
            const bool nextActive = secondX <= radialLimit + profileEpsilon;
            if (active != nextActive)
            {
                const double denominator = secondX - firstX;
                const double fraction = denominator == 0 ? 0 : (radialLimit - firstX) / denominator;
                const double crossingZ = firstZ + std::min(1.0, std::max(0.0, fraction)) * (secondZ - firstZ);
                if (active)
                {
                    if (startZ - crossingZ > profileEpsilon)
                        intervals.emplace_back(startZ, crossingZ);
                }
                else
                {
                    startZ = crossingZ;
                }
            }
            active = nextActive;
        }
        const double lastZ = this->samples.back().Z;
        if (active && startZ - lastZ > profileEpsilon)
            intervals.emplace_back(startZ, lastZ);
        return intervals;
    }

    std::vector<ReachableProfile::Interval> ReachableProfile::intervalsBetween(double lowerLimit,
                                                                               double upperLimit) const
    {
        if (!std::isfinite(lowerLimit) || !std::isfinite(upperLimit))
            throw std::invalid_argument("Radial limits must be finite");
        if (lowerLimit >= upperLimit)
            throw std::invalid_argument("Lower radial limit must be less than upper radial limit");

        const std::vector<Interval> included = this->intervalsBelow(upperLimit);
        const std::vector<Interval> excluded = this->intervalsBelow(lowerLimit);
        std::vector<Interval> intervals;
        size_t excludedIndex = 0;
        for (const Interval &interval : included)
        {
            const double high = interval.first;
            const double low = interval.second;
            while (excludedIndex < excluded.size() && excluded[excludedIndex].first > high + profileEpsilon)
                ++excludedIndex;
            double cursor = high;
            while (excludedIndex < excluded.size() && excluded[excludedIndex].first > low + profileEpsilon)
            {
                if (cursor - excluded[excludedIndex].first > profileEpsilon)
                    intervals.emplace_back(cursor, excluded[excludedIndex].first);
                cursor = std::min(cursor, excluded[excludedIndex].second);
                ++excludedIndex;
            }
            if (cursor - low > profileEpsilon)
                intervals.emplace_back(cursor, low);
        }
        return intervals;
    }

    double ReachableProfile::valueAt(double axialPosition) const
    {
        if (!std::isfinite(axialPosition))
            throw std::invalid_argument("Axial position must be finite");
        if (axialPosition > this->samples.front().Z || axialPosition < this->samples.back().Z)
            throw std::invalid_argument("Axial position is outside the reachable profile");

        const size_t index = std::lower_bound(this->ascendingZ.begin(), this->ascendingZ.end(), axialPosition) -
                             this->ascendingZ.begin();
        if (this->ascendingZ[index] == axialPosition)
            return this->ascending[index].X;
        const Point &low = this->ascending[index - 1];
        const Point &high = this->ascending[index];
        const double fraction = (axialPosition - low.Z) / (double(high.Z) - low.Z);
        return low.X + fraction * (double(high.X) - low.X);
    }

}
