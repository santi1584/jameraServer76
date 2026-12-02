// Count opens and closes without passing an already released handle to SQLite.
#include "database.h"
#include "configmanager.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <unistd.h>

static std::string databaseFile;
ConfigManager g_config;
ConfigManager::ConfigManager() {}
ConfigManager::~ConfigManager() {}
const std::string& ConfigManager::getString(uint32_t key) const
{
    assert(key == SQL_DB);
    return databaseFile;
}

static sqlite3* owned = nullptr;
static unsigned invalidCloses = 0;
static unsigned closed = 0;
extern "C" int __real_sqlite3_open(const char*, sqlite3**);
extern "C" int __wrap_sqlite3_open(const char* path, sqlite3** result)
{
    assert(!owned);
    const int status = __real_sqlite3_open(path, result);
    owned = *result;
    return status;
}
extern "C" int __real_sqlite3_close(sqlite3*);
extern "C" int __wrap_sqlite3_close(sqlite3* handle)
{
    if (!handle) return SQLITE_OK;
    if (handle != owned) {
        ++invalidCloses;
        return SQLITE_MISUSE;
    }
    owned = nullptr;
    ++closed;
    return __real_sqlite3_close(handle);
}

int main()
{
    char directory[] = "/tmp/jamera-sqlite-open-XXXXXX";
    assert(mkdtemp(directory));
    databaseFile = std::string(directory) + "/absent.db";
    {
        DatabaseSQLite db;
        assert(!db.isConnected());
        assert(access(databaseFile.c_str(), F_OK) == -1);
    }
    assert(invalidCloses == 0 && closed == 0);
    databaseFile = directory; // SQLite returns an error handle for a directory.
    {
        DatabaseSQLite db;
        assert(!db.isConnected());
    }
    assert(!owned && invalidCloses == 0 && closed == 1);
    databaseFile += "/fixture.db";
    std::ofstream(databaseFile.c_str()).close();
    {
        DatabaseSQLite db;
        assert(db.isConnected());
        assert(owned);
        assert(db.executeQuery("CREATE TABLE sample(val INTEGER)"));
        assert(db.executeQuery("INSERT INTO sample VALUES(73)"));
    }
    assert(!owned && invalidCloses == 0);
    {
        DatabaseSQLite db;
        assert(db.isConnected());
        assert(owned);
        sqlite3_stmt* statement = nullptr;
        assert(sqlite3_prepare_v2(owned, "SELECT val FROM sample", -1, &statement, nullptr) == SQLITE_OK);
        assert(sqlite3_step(statement) == SQLITE_ROW && sqlite3_column_int(statement, 0) == 73);
        assert(sqlite3_finalize(statement) == SQLITE_OK);
    }
    assert(!owned && invalidCloses == 0);
    assert(closed == 3);
    assert(unlink(databaseFile.c_str()) == 0);
    assert(rmdir(directory) == 0);
}
