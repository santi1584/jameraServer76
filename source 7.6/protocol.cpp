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

#include "definitions.h"

#if defined WIN32
#include <winerror.h>
#endif

#include "protocol.h"
#include "scheduler.h"
#include "connection.h"
#include "outputmessage.h"

#include "game.h"
#include "ioaccount.h"
#include "configmanager.h"
#include "tools.h"
extern ConfigManager g_config;
extern Game g_game;

std::atomic<unsigned> Protocol::liveCount(0);

void Protocol::authenticate(uint32_t account, const std::string& character, const std::string& password,
	std::function<void(Authentication)> finish, bool retry)
{
	std::string stored;
	int32_t scheme;
	auto accounts = IOAccount::instance();
	if(!account || !accounts->getPassword(account, character, stored, scheme) || (scheme != 0 && scheme != 1)){
		finish(Authentication::Rejected);
		return;
	}
	if(scheme == 0){
		// The legacy verifier uppercases the digest in place. Keep the original
		// bytes for the conditional database update.
		std::string legacy = stored;
		if(!passwordTest(password, legacy)){
			finish(Authentication::Rejected);
			return;
		}
		if(!g_config.getBool(ConfigManager::UPGRADE_PASSWORDS_TO_ARGON2ID)){
			finish(Authentication::Accepted);
			return;
		}
	}

	std::future<PasswordHashResult> job;
	try {
		job = submitPasswordHash(scheme == 0 ? PasswordHashOperation::Encode : PasswordHashOperation::Verify,
			password, scheme == 0 ? std::string() : stored);
	} catch(const std::system_error&) {
		// If a worker cannot start, retain the credential for the next login.
	}
	if(!job.valid()){
		finish(Authentication::Unavailable);
		return;
	}
	getConnection()->awaitPassword(std::move(job), [=](PasswordHashResult result) {
		if(result.status != PasswordHashResult::Verified){
			finish(result.status == PasswordHashResult::Rejected ? Authentication::Rejected : Authentication::Unavailable);
			return;
		}
		std::string current;
		int32_t currentScheme;
		if(!accounts->getPassword(account, character, current, currentScheme)){
			finish(Authentication::Rejected);
			return;
		}
		// The dispatcher may start its final save while the worker is hashing
		// or while the current credential is being read.
		if(g_game.getGameState() == GAME_STATE_SHUTDOWN){
			finish(Authentication::Unavailable);
			return;
		}
		if(current == stored && currentScheme == scheme){
			if(scheme == 1 || accounts->replaceLegacyPassword(account, stored, result.replacement)){
				finish(Authentication::Accepted);
				return;
			}
			// A refused write or a row locked by an administrative reset
			// should return promptly without retrying the password hash.
			if(!accounts->getPassword(account, character, current, currentScheme) ||
				(current == stored && currentScheme == scheme)){
				finish(Authentication::Unavailable);
				return;
			}
		}
		// A concurrent login may have converted the same credential, or an
		// operator may have reset it. Verify the current value at most once.
		if(retry)
			authenticate(account, character, password, finish, false);
		else
			finish(Authentication::Unavailable);
	});
}

void Protocol::onSendMessage(OutputMessage_ptr msg)
{
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Protocol::onSendMessage" << std::endl;
	#endif
	
	if(!m_rawMessages){
        msg->writeMessageLength();

	    if(msg == m_outputBuffer){
		    m_outputBuffer.reset();
	    }
    }
}

void Protocol::onRecvMessage(NetworkMessage& msg)
{
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Protocol::onRecvMessage" << std::endl;
	#endif

	parsePacket(msg);
}

OutputMessage_ptr Protocol::getOutputBuffer()
{
	if(m_outputBuffer){
		return m_outputBuffer;
	}
	else if(m_connection){
		m_outputBuffer = OutputMessagePool::getInstance()->getOutputMessage(this);
		return m_outputBuffer;
	}
	else{
		return OutputMessage_ptr();
	}
}

void Protocol::releaseProtocol()
{
	if(m_refCount > 0){
		//Reschedule it and try again.
		Scheduler::getScheduler().addEvent( createSchedulerTask(SCHEDULER_MINTICKS,
			boost::bind(&Protocol::releaseProtocol, this)));
	}
	else{
		deleteProtocolTask();
	}
}

void Protocol::deleteProtocolTask()
{
	//dispather thread
	assert(m_refCount == 0);
	setConnection(NULL);

	delete this;
}

uint32_t Protocol::getIP() const
{
	if(getConnection()){
		return getConnection()->getIP();
	}

	return 0;
}
