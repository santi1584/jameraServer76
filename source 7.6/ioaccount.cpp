//////////////////////////////////////////////////////////////////////
// OpenTibia - an opensource roleplaying game
//////////////////////////////////////////////////////////////////////
// Base class for the Account Loader/Saver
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

#include "definitions.h"
#include "ioaccount.h"

#include <algorithm>
#include <functional>
#include <sstream>

#include "database.h"
#include <iostream>

#include "configmanager.h"

extern ConfigManager g_config;

Account IOAccount::loadAccount(uint32_t accno)
{
	Account acc;

	Database* db = Database::instance();
	DBQuery query;
	DBResult* result;

	query << "SELECT `id`, `premend`, `warnings` FROM `accounts` WHERE `id` = " << accno;
	if((result = db->storeQuery(query.str()))){
		acc.accnumber = result->getDataInt("id");
		acc.premEnd = result->getDataInt("premend");
		acc.warnings = result->getDataInt("warnings");
		db->freeResult(result);

		query.str("");
		query << "SELECT `name` FROM `players` WHERE `account_id` = " << accno;
		if((result = db->storeQuery(query.str()))){
			do {
				std::string ss = result->getDataString("name");
				acc.charList.push_back(ss.c_str());
			} while(result->next());

			acc.charList.sort();
			db->freeResult(result);
		}
	}

	return acc;
}

bool IOAccount::saveAccount(Account acc)
{
	Database* db = Database::instance();
	DBQuery query;

	if (acc.premEnd > 0 && acc.premEnd < std::time(NULL)) {
		acc.premEnd = 0;
	}

	query << "UPDATE `accounts` SET `warnings` = " << acc.warnings << ", premend = " << acc.premEnd << " WHERE `id` = " << acc.accnumber;
	return db->executeQuery(query.str());
}

bool IOAccount::getPassword(uint32_t accno, const std::string& character, std::string& password, int32_t& scheme)
{
	Database* db = Database::instance();
	DBQuery query;
	query << "SELECT accounts.password, accounts.password_scheme FROM accounts ";
	if(!character.empty())
		query << "JOIN players ON players.account_id=accounts.id AND players.name=" << db->escapeString(character) << " ";
	query << "WHERE accounts.id=" << accno;
	DBResult* result = db->storeQuery(query.str());
	if(!result)
		return false;
	unsigned long length = 0;
	const char* bytes = result->getDataStream("password", length);
	if(!bytes){
		db->freeResult(result);
		return false;
	}
	password.assign(bytes, length);
	scheme = result->getDataInt("password_scheme");
	db->freeResult(result);
	return true;
}

bool IOAccount::replaceLegacyPassword(uint32_t accno, const std::string& previous, const std::string& encoded)
{
	// DBQuery holds the shared driver mutex through statement execution.
	DBQuery lock;
	return Database::instance()->replaceLegacyPassword(accno, previous, encoded);
}
