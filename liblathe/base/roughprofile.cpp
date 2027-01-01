#include "roughprofile.h"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace liblathe
{
    namespace roughprofile
    {
        namespace
        {
            constexpr double profileEpsilon = 1e-6;
            constexpr double sampledWallThreshold = SegmentGroup::offsetTolerance;
            constexpr double defeatureResolution = SegmentGroup::defeatureResolution;

            std::vector<Point> samples(const SegmentGroup &profile)
            {
                SegmentGroup copy = profile;
                copy.validate();
                const std::vector<Segment> segments = copy.getSegments();
                if (segments.empty())
                    throw std::invalid_argument("A roughing profile requires at least one segment");

                std::vector<Point> points;
                points.reserve(segments.size() + 1);
                points.push_back(segments.front().start);
                for (const Segment &segment : segments)
                {
                    if (segment.bulge != 0)
                        throw std::invalid_argument("A roughing profile must contain only straight segments");
                    points.push_back(segment.end);
                }
                for (size_t index = 0; index < points.size(); ++index)
                {
                    if (index + 1 < points.size() && points[index].Z <= points[index + 1].Z)
                        throw std::invalid_argument(
                            "Profile samples must be strictly ordered from high Z to low Z");
                }
                return points;
            }

            SegmentGroup makeGroup(const std::vector<Point> &points)
            {
                SegmentGroup group;
                return group.fromPoints(points);
            }

            double wallStep(const std::vector<Point> &points, size_t index)
            {
                const double step = double(points[index + 1].X) - points[index].X;
                return std::abs(step) > sampledWallThreshold ? step : 0;
            }

            std::vector<Point> widened(std::vector<Point> points)
            {
                std::vector<double> radial;
                radial.reserve(points.size());
                for (const Point &point : points)
                    radial.push_back(point.X);

                for (size_t index = 0; index + 1 < points.size(); ++index)
                {
                    if (wallStep(points, index) != 0)
                    {
                        const double outer = std::max<double>(points[index].X, points[index + 1].X);
                        radial[index] = std::max(radial[index], outer);
                        radial[index + 1] = std::max(radial[index + 1], outer);
                    }
                }

                std::vector<Point> result;
                result.reserve(points.size());
                for (size_t index = 0; index < points.size(); ++index)
                    result.emplace_back(radial[index], points[index].Z);
                return result;
            }

            std::vector<Point> ascending(const std::vector<Point> &points)
            {
                return std::vector<Point>(points.rbegin(), points.rend());
            }
        }

        SegmentGroup fromSamples(const SegmentGroup &profileSamples)
        {
            return makeGroup(widened(samples(profileSamples)));
        }

        SegmentGroup offset(const SegmentGroup &profile, double distance)
        {
            // Dilate the monotone radial boundary by the requested allowance.
            if (!std::isfinite(distance) || distance < 0)
                throw std::invalid_argument("Profile offset must be finite and non-negative");

            const std::vector<Point> points = samples(profile);
            const std::vector<Point> ascendingPoints = ascending(points);
            std::vector<double> ascendingZ;
            ascendingZ.reserve(ascendingPoints.size());
            for (const Point &point : ascendingPoints)
                ascendingZ.push_back(point.Z);

            std::vector<double> targetZs;
            for (const Point &point : points)
                targetZs.push_back(point.Z);
            if (distance != 0)
            {
                const int extensionSteps = std::max(
                    1, int(std::ceil(std::sqrt(distance / (2 * defeatureResolution)))));
                const double step = distance / extensionSteps;
                for (int index = 1; index <= extensionSteps; ++index)
                {
                    targetZs.push_back(points.front().Z + step * index);
                    targetZs.push_back(points.back().Z - step * index);
                }
            }
            std::sort(targetZs.begin(), targetZs.end(), std::greater<double>());
            targetZs.erase(std::unique(targetZs.begin(), targetZs.end()), targetZs.end());

            const long lastSpan = long(ascendingPoints.size()) - 2;
            std::vector<Point> offsetPoints;
            offsetPoints.reserve(targetZs.size());
            for (const double targetZ : targetZs)
            {
                const long first = std::max(
                    0L, long(std::lower_bound(ascendingZ.begin(), ascendingZ.end(), targetZ - distance) -
                             ascendingZ.begin()) - 1);
                const long last = std::min(
                    lastSpan, long(std::upper_bound(ascendingZ.begin(), ascendingZ.end(), targetZ + distance) -
                                   ascendingZ.begin()) - 1);
                double maximumX = -std::numeric_limits<double>::infinity();
                for (long index = first; index <= last; ++index)
                {
                    const double startX = ascendingPoints[index].X;
                    const double startZ = ascendingPoints[index].Z;
                    const double endX = ascendingPoints[index + 1].X;
                    const double endZ = ascendingPoints[index + 1].Z;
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
                                                            std::max(0.0, distance * distance -
                                                                             axialDelta * axialDelta));
                    maximumX = std::max(maximumX, candidateX);
                }
                if (!std::isfinite(maximumX))
                    throw std::invalid_argument("Profile offset could not be calculated");
                offsetPoints.emplace_back(maximumX, targetZ);
            }
            return makeGroup(offsetPoints);
        }

        std::vector<std::pair<double, double>> intervalsBelow(
            const SegmentGroup &profile, double radialLimit)
        {
            if (!std::isfinite(radialLimit))
                throw std::invalid_argument("Radial limit must be finite");

            const std::vector<Point> points = samples(profile);
            std::vector<std::pair<double, double>> intervals;
            bool active = points.front().X <= radialLimit + profileEpsilon;
            double startZ = points.front().Z;
            for (size_t index = 0; index + 1 < points.size(); ++index)
            {
                const double firstX = points[index].X;
                const double firstZ = points[index].Z;
                const double secondX = points[index + 1].X;
                const double secondZ = points[index + 1].Z;
                const bool nextActive = secondX <= radialLimit + profileEpsilon;
                if (active != nextActive)
                {
                    const double denominator = secondX - firstX;
                    const double fraction = denominator == 0 ? 0 : (radialLimit - firstX) / denominator;
                    const double crossingZ = firstZ + std::min(1.0, std::max(0.0, fraction)) *
                                                              (secondZ - firstZ);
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
            const double lastZ = points.back().Z;
            if (active && startZ - lastZ > profileEpsilon)
                intervals.emplace_back(startZ, lastZ);
            return intervals;
        }

        double valueAt(const SegmentGroup &profile, double axialPosition)
        {
            if (!std::isfinite(axialPosition))
                throw std::invalid_argument("Axial position must be finite");

            const std::vector<Point> points = samples(profile);
            if (axialPosition > points.front().Z || axialPosition < points.back().Z)
                throw std::invalid_argument("Axial position is outside the reachable profile");
            const std::vector<Point> ascendingPoints = ascending(points);
            const auto found = std::lower_bound(
                ascendingPoints.begin(), ascendingPoints.end(), axialPosition,
                [](const Point &point, double z) { return point.Z < z; });
            if (found->Z == axialPosition)
                return found->X;
            const Point &low = *(found - 1);
            const Point &high = *found;
            const double fraction = (axialPosition - low.Z) / (double(high.Z) - low.Z);
            return low.X + fraction * (double(high.X) - low.X);
        }

        std::vector<std::tuple<double, double, int>> walls(const SegmentGroup &profile)
        {
            const std::vector<Point> points = samples(profile);
            std::vector<std::tuple<double, double, int>> result;
            for (size_t index = 0; index + 1 < points.size(); ++index)
            {
                const double step = wallStep(points, index);
                const Point &current = points[index];
                const Point &following = points[index + 1];
                if (step > 0 && !(index > 0 && wallStep(points, index - 1) > 0))
                    result.emplace_back(current.Z, current.X, -1);
                if (step < 0 &&
                    !(index + 2 < points.size() && wallStep(points, index + 1) < 0))
                    result.emplace_back(following.Z, following.X, 1);
            }
            return result;
        }
    }
}
