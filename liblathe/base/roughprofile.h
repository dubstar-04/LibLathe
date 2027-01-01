#ifndef RoughProfile_H
#define RoughProfile_H

#include <tuple>
#include <utility>
#include <vector>

#include "segmentgroup.h"

namespace liblathe
{
    namespace roughprofile
    {
        // Convert descending-Z defeature samples to a conservative polyline.
        SegmentGroup fromSamples(const SegmentGroup &samples);
        SegmentGroup offset(const SegmentGroup &profile, double distance);
        std::vector<std::pair<double, double>> intervalsBelow(
            const SegmentGroup &profile, double radialLimit);
        double valueAt(const SegmentGroup &profile, double axialPosition);
        std::vector<std::tuple<double, double, int>> walls(const SegmentGroup &profile);
    }
}

#endif
