#include "logger.h"

#include <cassert>
#include <iostream>
#include <sstream>

int main()
{
    std::ostringstream normal;
    std::ostringstream errors;
    auto* previousNormal = std::cout.rdbuf(normal.rdbuf());
    auto* previousErrors = std::cerr.rdbuf(errors.rdbuf());
    Logger::writeConsole(LOGTYPE_EVENT, "redirected event");
    Logger::writeConsole(LOGTYPE_ERROR, "redirected error");
    std::cout.rdbuf(previousNormal);
    std::cerr.rdbuf(previousErrors);
    assert(normal.str().find("Z [INFO] redirected event\n") != std::string::npos);
    assert(errors.str().find("Z [ERROR] redirected error\n") != std::string::npos);
}
