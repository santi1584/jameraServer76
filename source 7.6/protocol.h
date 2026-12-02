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

#ifndef __OTSERV_PROTOCOL_H__
#define __OTSERV_PROTOCOL_H__

#include <stdio.h>
#include <boost/utility.hpp>
#include <boost/shared_ptr.hpp>

class NetworkMessage;
class OutputMessage;
#include <functional>

class Connection;
typedef boost::shared_ptr<OutputMessage> OutputMessage_ptr;

#define CLIENT_VERSION_MIN 761
#define CLIENT_VERSION_MAX 761

#define STRING_CLIENT_VERSION "Please download the new client version from our website. http://www.jamera.com.br"

#include <atomic>

class Protocol : boost::noncopyable
{
public:
	Protocol(Connection* connection)
	{
		++liveCount;
		m_connection = connection;
		m_rawMessages = false;
		m_refCount = 0;
	}

	virtual ~Protocol() { --liveCount; }
	static bool hasLiveProtocols() { return liveCount.load() != 0; }

	virtual void parsePacket(NetworkMessage& msg){};

	void onSendMessage(OutputMessage_ptr msg);
	void onRecvMessage(NetworkMessage& msg);
	virtual void onRecvFirstMessage(NetworkMessage& msg) = 0;

	Connection* getConnection() { return m_connection;}
	const Connection* getConnection() const { return m_connection;}
	void setConnection(Connection* connection) { m_connection = connection; }

	uint32_t getIP() const;
	int32_t addRef() {return ++m_refCount;}
	int32_t unRef() {return --m_refCount;}

protected:
	enum class Authentication { Accepted, Rejected, Unavailable };
	void authenticate(uint32_t account, const std::string& character, const std::string& password,
		std::function<void(Authentication)> finish, bool retry = true);

	//Use this function for autosend messages only
	OutputMessage_ptr getOutputBuffer();
	
	void setRawMessages(bool value) { m_rawMessages = value; }

	virtual void releaseProtocol();
	virtual void deleteProtocolTask();
	friend class Connection;

private:

	OutputMessage_ptr m_outputBuffer;
	static std::atomic<unsigned> liveCount;
	Connection* m_connection;
	bool m_rawMessages;
	uint32_t m_refCount;
};

#endif
