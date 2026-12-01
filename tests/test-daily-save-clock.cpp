#include "dailysave.h"
#include <cassert>

int main()
{
    uint32_t warning = 20;
    // 05:39:59, 05:40:00, and 05:40:01 before a 06:00 save.
    assert(firstSaveWarningDelay(1201000, 39, 59, warning) == 1000 && warning == 20);
    const uint32_t due = firstSaveWarningDelay(1200000, 40, 0, warning);
    assert(due > 0 && due <= 50 && warning == 20);
    assert(firstSaveWarningDelay(1199000, 40, 1, warning) == 59000 && warning == 19);
    // Inside the last minute, the next minute is the save itself.
    assert(firstSaveWarningDelay(1000, 59, 59, warning) == 1000 && warning == 0);
    // With no warning configured, schedule the save at its original time.
    assert(firstSaveWarningDelay(3600000, 0, 0, warning) == 3600000 && warning == 0);
}
