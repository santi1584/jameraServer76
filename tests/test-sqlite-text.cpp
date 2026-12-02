#include "database.h"
#include "databasesqlite.h"
#include <cassert>

class SQLiteText : public DatabaseSQLite {
public:
    using DatabaseSQLite::_parse;
};

int main()
{
    sqlite3* db = nullptr;
    assert(sqlite3_open(":memory:", &db) == SQLITE_OK);
    const char* labels[] = {"dock west", "dock \"west\"", "captain's `dock`", "''`east`"};
    for (const std::string name : labels) {
        char* select = sqlite3_mprintf("SELECT %Q AS `name`", name.c_str());
        assert(select);
        const std::string prepared = SQLiteText::_parse(select);
        sqlite3_free(select);
        sqlite3_stmt* statement = nullptr;
        assert(sqlite3_prepare_v2(db, prepared.c_str(), -1, &statement, nullptr) == SQLITE_OK);
        assert(sqlite3_step(statement) == SQLITE_ROW);
        assert(reinterpret_cast<const char*>(sqlite3_column_text(statement, 0)) == name);
        assert(sqlite3_step(statement) == SQLITE_DONE);
        assert(sqlite3_finalize(statement) == SQLITE_OK);
    }
    assert(sqlite3_close(db) == SQLITE_OK);
}
