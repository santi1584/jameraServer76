#ifndef OTSERV_DAILY_SAVE_H
#define OTSERV_DAILY_SAVE_H

#include <cstdint>

inline uint32_t firstSaveWarningDelay(uint32_t remainingMs, unsigned minute,
                                      unsigned second, uint32_t& warningMinutes)
{
    const uint32_t warningMs = warningMinutes * 60000;
    if (remainingMs < warningMs) {
        warningMinutes = 59 - minute;
        return (60 - second) * 1000;
    }
    // A warning due now runs on the scheduler's next tick.
    return remainingMs == warningMs ? 1 : remainingMs - warningMs;
}

#endif
