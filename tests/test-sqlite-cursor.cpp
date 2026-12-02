#include "database.h"
#include "databasesqlite.h"
#include <cassert>

// Exercise the production cursor independently of server initialization.
class Cursor : public SQLiteResult {
public:
    explicit Cursor(sqlite3_stmt* statement) : SQLiteResult(statement) {}
};

int main()
{
    sqlite3* db = nullptr;
    assert(sqlite3_open(":memory:", &db) == SQLITE_OK);
    for (bool interrupt : {false, true}) {
        sqlite3_stmt* statement = nullptr;
        assert(sqlite3_prepare_v2(db, "SELECT 73 AS coins UNION ALL SELECT 19",
                                  -1, &statement, nullptr) == SQLITE_OK);
        Cursor rows(statement);
        assert(rows.next() && rows.getDataInt("coins") == 73);
        if (interrupt) {
            sqlite3_interrupt(db);
        } else {
            assert(rows.next() && rows.getDataInt("coins") == 19);
        }
        assert(!rows.next());
        assert(rows.hasReadError() == interrupt);
    }
    assert(sqlite3_close(db) == SQLITE_OK);
}
