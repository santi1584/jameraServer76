//////////////////////////////////////////////////////////////////////
// OpenTibia - an opensource roleplaying game
//////////////////////////////////////////////////////////////////////
//
//////////////////////////////////////////////////////////////////////
// This program is free software; you can redistribute it and/or
// modify it under the terms of the GNU General Public License
// as published by the Free Software Foundation; either version 2
// of the License, or (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program; if not, write to the Free Software Foundation,
// Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA.
//////////////////////////////////////////////////////////////////////

#include "otpch.h"
#include <memory>

#include <iostream>

#if defined __WINDOWS__ || defined WIN32
#include <winsock2.h>
#endif

#include "database.h"
#include "databasemysql.h"
#ifdef __MYSQL_ALT_INCLUDE__
#include "errmsg.h"
#else
#include <mysql/errmsg.h>
#endif

#include "configmanager.h"
extern ConfigManager g_config;

/** DatabaseMySQL definitions */

DatabaseMySQL::DatabaseMySQL()
{
	m_connected = false;

	// connection handle initialization
	if(!mysql_init(&m_handle)){
		std::cout << "Failed to initialize MySQL connection handle." << std::endl;
		return;
	}

	// The stock 7.6 protocol sends Latin-1 bytes, including names and access lists.
	if(mysql_options(&m_handle, MYSQL_SET_CHARSET_NAME, "latin1") != 0){
		std::cout << "Could not select the stock client character set: " << mysql_error(&m_handle) << std::endl;
		return;
	}

	// automatic reconnect
#if MYSQL_VERSION_ID >= 80000 && !defined(MARIADB_BASE_VERSION)
	bool reconnect = true;
#else
	my_bool reconnect = true;
#endif
	mysql_options(&m_handle, MYSQL_OPT_RECONNECT, &reconnect);

	// connects to database
	if(!mysql_real_connect(&m_handle, g_config.getString(ConfigManager::SQL_HOST).c_str(), g_config.getString(ConfigManager::SQL_USER).c_str(), g_config.getString(ConfigManager::SQL_PASS).c_str(), g_config.getString(ConfigManager::SQL_DB).c_str(), g_config.getNumber(ConfigManager::SQL_PORT), NULL, 0)){
		std::cout << "Failed to connect to database. MYSQL ERROR: " << mysql_error(&m_handle) << std::endl;
		return;
	}

	if(MYSQL_VERSION_ID < 50019){
		//mySQL servers < 5.0.19 has a bug where MYSQL_OPT_RECONNECT is (incorrectly) reset by mysql_real_connect calls
		//See http://dev.mysql.com/doc/refman/5.0/en/mysql-options.html for more information.
		mysql_options(&m_handle, MYSQL_OPT_RECONNECT, &reconnect);
		std::cout << "[Warning] Outdated mySQL server detected. Consider upgrading to a newer version." << std::endl;
	}

	m_connected = true;
}

DatabaseMySQL::~DatabaseMySQL()
{
	mysql_close(&m_handle);
}

bool DatabaseMySQL::getParam(DBParam_t param)
{
	switch(param){
	case DBPARAM_MULTIINSERT:
		return true;
		break;
	default:
		return false;
		break;
	}
}

bool DatabaseMySQL::beginTransaction()
{
	return executeQuery("BEGIN");
}

bool DatabaseMySQL::rollback()
{
	if(!m_connected)
		return false;

	#ifdef __DEBUG_SQL__
	std::cout << "ROLLBACK" << std::endl;
	#endif

	if( mysql_rollback(&m_handle) != 0){
		std::cout << "mysql_rollback(): MYSQL ERROR: " << mysql_error(&m_handle) << std::endl;
		return false;
	}

	return true;
}

bool DatabaseMySQL::commit()
{
	if(!m_connected)
		return false;

	#ifdef __DEBUG_SQL__
	std::cout << "COMMIT" << std::endl;
	#endif
	if( mysql_commit(&m_handle) != 0){
		std::cout << "mysql_commit(): MYSQL ERROR: " << mysql_error(&m_handle) << std::endl;
	return false;
}

	return true;
}

bool DatabaseMySQL::replaceLegacyPassword(uint32_t id, const std::string& previous, const std::string& encoded)
{
	if(!m_connected)
		return false;

	// Only a row-locking account table can serialize a concurrent password
	// reset with this read and update. Never send the old password to SQL.
	DBTransaction transaction(this);
	if(!transaction.begin())
		return false;
	DBQuery select;
	select << "SELECT password,password_scheme FROM accounts WHERE id=" << id << " FOR UPDATE NOWAIT";
	DBResult* result = storeQuery(select.str());
	if(!result)
		return false;
	unsigned long length = 0;
	const char* value = result->getDataStream("password", length);
	bool matches = result->getDataInt("password_scheme") == 0 && value &&
		previous.size() == length && previous.compare(0, length, value, length) == 0;
	freeResult(result);
	if(!matches)
		return false;

	// The SELECT retains a metadata lock through commit, including this
	// engine check. Decline conversion on custom non-transactional tables.
	result = storeQuery("SELECT ENGINE AS engine FROM information_schema.TABLES "
		"WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='accounts'");
	if(!result)
		return false;
	bool rowLocking = result->getDataString("engine") == "InnoDB";
	freeResult(result);
	if(!rowLocking)
		return false;

	static const char sql[] = "UPDATE accounts SET password=?,password_scheme=1 WHERE id=? AND password_scheme=0";
	std::unique_ptr<MYSQL_STMT, decltype(&mysql_stmt_close)> statement(mysql_stmt_init(&m_handle), mysql_stmt_close);
	if(!statement || mysql_stmt_prepare(statement.get(), sql, sizeof(sql) - 1))
		return false;

	MYSQL_BIND params[2] = {};
	unsigned long size = static_cast<unsigned long>(encoded.size());
	params[0].buffer_type = MYSQL_TYPE_STRING;
	params[0].buffer = const_cast<char*>(encoded.data());
	params[0].buffer_length = size;
	params[0].length = &size;
	params[1].buffer_type = MYSQL_TYPE_LONG;
	params[1].buffer = &id;
	params[1].is_unsigned = true;
	if(mysql_stmt_bind_param(statement.get(), params) || mysql_stmt_execute(statement.get()) ||
		mysql_stmt_affected_rows(statement.get()) != 1)
		return false;
	return transaction.commit();
}

bool DatabaseMySQL::executeQuery(const std::string &query)
{
	if(!m_connected || !recoverTransaction())
		return false;

	#ifdef __DEBUG_SQL__
	std::cout << "MYSQL QUERY: " << query << std::endl;
	#endif

	bool state = true;

	// executes the query
	if(mysql_real_query(&m_handle, query.c_str(), query.length()) != 0){
		std::cout << "mysql_real_query(): " << query << ": MYSQL ERROR: " << mysql_error(&m_handle) << std::endl;
		int error = mysql_errno(&m_handle);

		if(error == CR_SERVER_LOST || error == CR_SERVER_GONE_ERROR){
			m_connected = false;
		}

		state = false;
	}

	// we should call that every time as someone would call executeQuery('SELECT...')
	// as it is described in MySQL manual: "it doesn't hurt" :P
	MYSQL_RES* m_res = mysql_store_result(&m_handle);

	if(m_res)
		mysql_free_result(m_res);

	return state;
}

DBResult* DatabaseMySQL::storeQuery(const std::string &query)
{
	if(!m_connected || !recoverTransaction())
		return NULL;

	#ifdef __DEBUG_SQL__
	std::cout << "MYSQL QUERY: " << query << std::endl;
	#endif

	// executes the query
	if(mysql_real_query(&m_handle, query.c_str(), query.length()) != 0){
		std::cout << "mysql_real_query(): " << query << ": MYSQL ERROR: " << mysql_error(&m_handle) << std::endl;
		int error = mysql_errno(&m_handle);

		if(error == CR_SERVER_LOST || error == CR_SERVER_GONE_ERROR){
			m_connected = false;
		}

	}

	// we should call that every time as someone would call executeQuery('SELECT...')
	// as it is described in MySQL manual: "it doesn't hurt" :P
	MYSQL_RES* m_res = mysql_store_result(&m_handle);

	// error occured
	if(!m_res){
		//std::cout << "mysql_store_result(): " << query << ": MYSQL ERROR: " << mysql_error(&m_handle) << std::endl;
		int error = mysql_errno(&m_handle);

		if(error == CR_SERVER_LOST || error == CR_SERVER_GONE_ERROR){
			m_connected = false;
		}

		return NULL;
	}

	// retriving results of query
	DBResult* res = new MySQLResult(m_res);
	return verifyResult(res);
}

std::string DatabaseMySQL::escapeString(const std::string &s)
{
	return escapeBlob( s.c_str(), s.length() );
}

std::string DatabaseMySQL::escapeBlob(const char* s, uint32_t length)
{
	// remember about quoiting even an empty string!
	if(!s)
		return std::string("''");

	// the worst case is 2n + 1
	char* output = new char[length * 2 + 1];

	// quotes escaped string and frees temporary buffer
	mysql_real_escape_string(&m_handle, output, s, length);
	std::string r = "'";
	r += output;
	r += "'";
	delete[] output;
	return r;
}

void DatabaseMySQL::freeResult(DBResult* res)
{
	delete (MySQLResult*)res;
}

/** MySQLResult definitions */

int32_t MySQLResult::getDataInt(const std::string &s)
{
	listNames_t::iterator it = m_listNames.find(s);
	if(it != m_listNames.end() ){
		if(m_row[it->second] == NULL){
			return 0;
		}
		else{
			return atoi(m_row[it->second]);
		}
	}

	std::cout << "Error during getDataInt(" << s << ")." << std::endl;
	return 0; // Failed
}

int64_t MySQLResult::getDataLong(const std::string &s)
{
	listNames_t::iterator it = m_listNames.find(s);
	if(it != m_listNames.end()){
		if(m_row[it->second] == NULL){
			return 0;
		}
		else{
			return ATOI64(m_row[it->second]);
		}
	}

	std::cout << "Error during getDataLong(" << s << ")." << std::endl;
	return 0; // Failed
}

std::string MySQLResult::getDataString(const std::string &s)
{
	listNames_t::iterator it = m_listNames.find(s);
	if(it != m_listNames.end() ){
		if(m_row[it->second] == NULL)
			return std::string("");
		else
			return std::string(m_row[it->second]);
	}

	std::cout << "Error during getDataString(" << s << ")." << std::endl;
	return std::string(""); // Failed
}

const char* MySQLResult::getDataStream(const std::string &s, unsigned long &size)
{
	listNames_t::iterator it = m_listNames.find(s);
	if(it != m_listNames.end() ){
		if(m_row[it->second] == NULL){
			size = 0;
			return NULL;
		}
		else{
			size = mysql_fetch_lengths(m_handle)[it->second];
			return m_row[it->second];
		}
	}

	std::cout << "Error during getDataStream(" << s << ")." << std::endl;
	size = 0;
	return NULL;
}

bool MySQLResult::next()
{
	m_row = mysql_fetch_row(m_handle);
	return m_row != NULL;
}

MySQLResult::MySQLResult(MYSQL_RES* res)
{
	m_handle = res;
	m_listNames.clear();

	MYSQL_FIELD* field;
	int32_t i = 0;
	while((field = mysql_fetch_field(m_handle))){
		m_listNames[field->name] = i;
		i++;
	}
}

MySQLResult::~MySQLResult()
{
	mysql_free_result(m_handle);
}
