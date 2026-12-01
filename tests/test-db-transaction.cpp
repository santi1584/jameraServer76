// Build with -DMULTI_SQL_DRIVERS to use the production transaction guard with
// a real backend that supports deferred foreign key checks at COMMIT.
#include "database.h"
#include <sqlite3.h>
#include <cassert>
#include <cstdio>
#include <type_traits>

static_assert(!std::is_copy_constructible<DBTransaction>::value, "transaction ownership must stay unique");

class TestDatabase : public Database {
public:
	TestDatabase()
	{
		assert(sqlite3_open(":memory:", &handle) == SQLITE_OK);
		assert(exec("PRAGMA foreign_keys=ON"));
		assert(exec("CREATE TABLE parent(id INTEGER PRIMARY KEY)"));
		assert(exec("CREATE TABLE child(id INTEGER REFERENCES parent(id) DEFERRABLE INITIALLY DEFERRED)"));
	}
	~TestDatabase() { sqlite3_close(handle); }
	bool exec(const char* sql) { return sqlite3_exec(handle, sql, nullptr, nullptr, nullptr) == SQLITE_OK; }
	bool executeQuery(const std::string& sql) override
	{
		return recoverTransaction() && exec(sql.c_str());
	}
	bool active() const { return sqlite3_get_autocommit(handle) == 0; }
	int rows(const char* query)
	{
		sqlite3_stmt* statement = nullptr;
		assert(sqlite3_prepare_v2(handle, query, -1, &statement, nullptr) == SQLITE_OK);
		assert(sqlite3_step(statement) == SQLITE_ROW);
		int result = sqlite3_column_int(statement, 0);
		sqlite3_finalize(statement);
		return result;
	}
	unsigned refusedRollbacks = 0;
	unsigned rollbackCalls = 0;
private:
	bool beginTransaction() override { return exec("BEGIN"); }
	bool commit() override { return exec("COMMIT"); }
	bool rollback() override
	{
		++rollbackCalls;
		if(refusedRollbacks){
			--refusedRollbacks;
			return false;
		}
		return exec("ROLLBACK");
	}
	sqlite3* handle = nullptr;
};

int main()
{
	bool passed = true;
	{
		TestDatabase db;
		{
			DBTransaction save(&db);
			assert(save.begin());
			assert(db.exec("INSERT INTO child VALUES(7)"));
			assert(!save.commit());
		}
		if(db.active() || db.rows("SELECT COUNT(*) FROM child") != 0){
			std::fputs("failed commit retained the uncommitted child row\n", stderr);
			passed = false;
		}
	}
	{
		TestDatabase db;
		assert(db.exec("BEGIN"));
		assert(db.exec("INSERT INTO parent VALUES(7)"));
		{
			DBTransaction nested(&db);
			assert(!nested.begin());
		}
		if(!db.active() || db.rows("SELECT COUNT(*) FROM parent") != 1){
			std::fputs("failed begin rolled back the caller's row\n", stderr);
			passed = false;
		}
	}
	{
		TestDatabase db;
		DBTransaction save(&db);
		assert(save.begin());
		assert(db.exec("INSERT INTO parent VALUES(7)"));
		assert(save.commit());
		assert(!save.commit());
		assert(!db.active() && db.rows("SELECT COUNT(*) FROM parent") == 1);
	}
	{
		TestDatabase db;
		db.refusedRollbacks = 1;
		{
			DBTransaction save(&db);
			assert(save.begin());
			assert(!save.begin());
			assert(db.exec("INSERT INTO child VALUES(9)"));
			assert(!save.commit());
			assert(db.active() && db.rollbackCalls == 1);
			assert(!save.commit());
		}
		assert(!db.active() && db.rollbackCalls == 2);
		assert(db.rows("SELECT COUNT(*) FROM child") == 0);
	}
	{
		TestDatabase db;
		db.refusedRollbacks = 3;
		{
			DBTransaction save(&db);
			assert(save.begin());
			assert(db.exec("INSERT INTO child VALUES(9)"));
			assert(!save.commit());
		}
		assert(db.active() && db.rollbackCalls == 2);
		DBTransaction retry(&db);
		assert(!retry.begin());
		assert(retry.begin());
		assert(db.exec("INSERT INTO parent VALUES(10)"));
		assert(retry.commit());
		assert(!db.active() && db.rows("SELECT COUNT(*) FROM child") == 0);
		assert(db.rows("SELECT COUNT(*) FROM parent") == 1);
	}
	{
		TestDatabase db;
		db.refusedRollbacks = 2;
		{
			DBTransaction save(&db);
			assert(save.begin());
			assert(db.exec("INSERT INTO parent VALUES(7)"));
		}
		assert(!db.executeQuery("INSERT INTO parent VALUES(8)"));
		assert(db.active() && db.rows("SELECT COUNT(*) FROM parent") == 1);
		assert(db.executeQuery("INSERT INTO parent VALUES(9)"));
		assert(!db.active() && db.rows("SELECT SUM(id) FROM parent") == 9);
	}
	return passed ? 0 : 1;
}
