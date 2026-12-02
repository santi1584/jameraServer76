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

#include "protocol.h"
#include "outputmessage.h"
#include "protocol76.h"
#include "protocollogin.h"
#include "status.h"
#include "tasks.h"
#include "scheduler.h"
#include "connection.h"

#include <algorithm>
#include <boost/bind.hpp>

#ifdef __ENABLE_SERVER_DIAGNOSTIC__
uint32_t Connection::connectionCount = 0;
#endif

Connection* ConnectionManager::createConnection(boost::asio::io_service& io_service, int packetRate)
{
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Create new Connection" << std::endl;
	#endif

	boost::recursive_mutex::scoped_lock lockClass(m_connectionManagerLock);
	Connection* connection = new Connection(io_service, packetRate);
	m_connections.push_back(connection);
	return connection;
}

void ConnectionManager::releaseConnection(Connection* connection)
{
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Releasing connection" << std::endl;
	#endif

	boost::recursive_mutex::scoped_lock lockClass(m_connectionManagerLock);
	std::list<Connection*>::iterator it =
		std::find(m_connections.begin(), m_connections.end(), connection);

	if(it != m_connections.end()){
		m_connections.erase(it);
	}
	else{
		std::cout << "Error: [ConnectionManager::releaseConnection] Connection not found" << std::endl;
	}
}

bool ConnectionManager::empty()
{
	boost::recursive_mutex::scoped_lock lock(m_connectionManagerLock);
	return m_connections.empty();
}

void ConnectionManager::closeAll(Connection* pendingAccept)
{
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Closing all connections" << std::endl;
	#endif
	boost::recursive_mutex::scoped_lock lockClass(m_connectionManagerLock);
	for(std::list<Connection*>::iterator it = m_connections.begin(); it != m_connections.end(); ++it){
		if(*it == pendingAccept)
			continue;
		boost::recursive_mutex::scoped_lock socketLock((*it)->m_connectionLock);
		(*it)->closeConnection();
		boost::system::error_code error;
		(*it)->m_socket.cancel(error);
	}
}


//*****************

void Connection::closeConnection()
{
	//any thread
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Connection::closeConnection" << std::endl;
	#endif

	boost::recursive_mutex::scoped_lock lockClass(m_connectionLock);
	if(m_closeState != CLOSE_STATE_NONE)
		return;

	m_closeState = CLOSE_STATE_REQUESTED;

	Dispatcher::getDispatcher().addTask(
		createTask(boost::bind(&Connection::closeConnectionTask, this)));
}

void Connection::closeConnectionTask()
{
	//dispatcher thread
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Connection::closeConnectionTask" << std::endl;
	#endif

	m_connectionLock.lock();
	if(m_closeState != CLOSE_STATE_REQUESTED){
		std::cout << "Error: [Connection::closeConnectionTask] m_closeState = " << m_closeState << std::endl;
		m_connectionLock.unlock();
		return;
	}

	m_closeState = CLOSE_STATE_CLOSING;

	if(m_protocol){
		Dispatcher::getDispatcher().addTask(
			createTask(boost::bind(&Protocol::releaseProtocol, m_protocol)));
		m_protocol->setConnection(NULL);
		m_protocol = NULL;
	}

	if(!closingConnection()){
		m_connectionLock.unlock();
	}
}

bool Connection::closingConnection()
{
	//any thread
	#ifdef __DEBUG_NET_DETAIL__
	std::cout << "Connection::closingConnection" << std::endl;
	#endif

	if(m_pendingWrite == 0 || m_writeError == true){
		if(!m_socketClosed){
			#ifdef __DEBUG_NET_DETAIL__
			std::cout << "Closing socket" << std::endl;
			#endif

			boost::system::error_code error;
			m_socket.shutdown(boost::asio::ip::tcp::socket::shutdown_both, error);
			if(error){
				if(error == boost::asio::error::not_connected){
					//Transport endpoint is not connected.
				}
				else{
					PRINT_ASIO_ERROR("Shutdown");
				}
			}
			m_socket.close(error);
			m_socketClosed = true;
			if(error){
				PRINT_ASIO_ERROR("Close");
			}
		}

		if(m_pendingRead == 0){
			#ifdef __DEBUG_NET_DETAIL__
			std::cout << "Deleting Connection" << std::endl;
			#endif

			m_connectionLock.unlock();

			Dispatcher::getDispatcher().addTask(
				createTask(boost::bind(&Connection::releaseConnection, this)));

			return true;
		}
	}
	return false;
}

void Connection::releaseConnection()
{
	if(m_refCount > 0){
		//Reschedule it and try again.
		Scheduler::getScheduler().addEvent( createSchedulerTask(SCHEDULER_MINTICKS,
			boost::bind(&Connection::releaseConnection, this)));
	}
	else {
		deleteConnectionTask();
	}
}

void Connection::deleteConnectionTask()
{
	//dispather thread
	assert(m_refCount == 0);

	delete this;
}

// The worker owns only the credential computation. The timer returns the result
// under the same socket lock as packet parsing. While armed it counts as a
// pending operation, so closing the connection cannot free the callback target.
struct Connection::PendingPassword {
	PendingPassword(boost::asio::io_service& service, std::future<PasswordHashResult> result,
			std::function<void(PasswordHashResult)> finish) :
		timer(service), result(std::move(result)), finish(std::move(finish)) {}
	boost::asio::deadline_timer timer;
	std::future<PasswordHashResult> result;
	std::function<void(PasswordHashResult)> finish;
};

void Connection::awaitPassword(std::future<PasswordHashResult> result, std::function<void(PasswordHashResult)> finish)
{
	auto pending = std::make_shared<PendingPassword>(m_service, std::move(result), std::move(finish));
	pollPassword(pending);
}

void Connection::pollPassword(const std::shared_ptr<PendingPassword>& pending)
{
	pending->timer.expires_from_now(boost::posix_time::milliseconds(10));
	++m_pendingRead;
	pending->timer.async_wait([this, pending](const boost::system::error_code& error) {
		checkPassword(pending, error);
	});
}

void Connection::checkPassword(const std::shared_ptr<PendingPassword>& pending, const boost::system::error_code& error)
{
	m_connectionLock.lock();
	--m_pendingRead;
	if(m_closeState == CLOSE_STATE_CLOSING){
		if(!closingConnection())
			m_connectionLock.unlock();
		return;
	}
	boost::unique_lock<boost::recursive_mutex> lock(m_connectionLock, boost::adopt_lock);
	if(m_closeState != CLOSE_STATE_NONE)
		return;
	if(error){
		closeConnection();
		return;
	}
	if(pending->result.wait_for(std::chrono::seconds(0)) != std::future_status::ready){
		pollPassword(pending);
		return;
	}
	PasswordHashResult result = {PasswordHashResult::Failed, {}};
	try {
		result = pending->result.get();
	} catch(const std::exception&) {
		// A failed job must never be treated as valid credentials.
	}
	pending->finish(std::move(result));
}

void Connection::acceptConnection()
{
	// Read size of te first packet
	m_pendingRead++;
	boost::asio::async_read(m_socket,
		boost::asio::buffer(m_msg.getBuffer(), NetworkMessage::header_length),
		boost::bind(&Connection::parseHeader, this, boost::asio::placeholders::error));
}

void Connection::parseHeader(const boost::system::error_code& error)
{
	m_connectionLock.lock();
	m_pendingRead--;
	if(m_closeState == CLOSE_STATE_CLOSING){
		if(!closingConnection()){
			m_connectionLock.unlock();
		}
		return;
	}

	int32_t size = m_msg.decodeHeader();
	if(!error && size > 0 && size < NETWORKMESSAGE_MAXSIZE - 16){
		// Read packet content
		m_pendingRead++;
		m_msg.setMessageLength(size + NetworkMessage::header_length);
		boost::asio::async_read(m_socket, boost::asio::buffer(m_msg.getBodyBuffer(), size),
			boost::bind(&Connection::parsePacket, this, boost::asio::placeholders::error));
	}
	else{
		handleReadError(error);
	}
	m_connectionLock.unlock();
}

bool Connection::consumePacketCredit()
{
	if(m_packetRate == 0)
		return true;

	const auto now = std::chrono::steady_clock::now();
	const std::chrono::duration<double> elapsed = now - m_packetUpdate;
	m_packetUpdate = now;
	m_packetCredit = std::min<double>(m_packetRate, m_packetCredit + elapsed.count() * m_packetRate);
	if(m_packetCredit < 1)
		return false;

	--m_packetCredit;
	return true;
}

void Connection::parsePacket(const boost::system::error_code& error)
{
	m_connectionLock.lock();
	m_pendingRead--;
	if(m_closeState == CLOSE_STATE_CLOSING){
		if(!closingConnection()){
			m_connectionLock.unlock();
		}
		return;
	}

	if(!error){
		if(!consumePacketCredit()){
			closeConnection();
			m_connectionLock.unlock();
			return;
		}
		// Protocol selection
		if(!m_protocol){
			// Protocol depends on the first byte of the packet
			uint8_t protocolId = m_msg.GetByte();
			switch(protocolId){
			case 0x01: // Login server protocol
				m_protocol = new ProtocolLogin(this);
				break;
			case 0x0A: // World server protocol
				m_protocol = new Protocol76(this);
				break;
			case 0xFF: // Status protocol
				m_protocol = new ProtocolStatus(this);
				break;
			default:
				// No valid protocol
				closeConnection();
				m_connectionLock.unlock();
				return;
				break;
			}
			m_protocol->onRecvFirstMessage(m_msg);
		}
		else{
			// Send the packet to the current protocol
			m_protocol->onRecvMessage(m_msg);
		}

		// Wait to the next packet
		m_pendingRead++;
		boost::asio::async_read(m_socket,
			boost::asio::buffer(m_msg.getBuffer(), NetworkMessage::header_length),
			boost::bind(&Connection::parseHeader, this, boost::asio::placeholders::error));
	}
	else{
		handleReadError(error);
	}
	m_connectionLock.unlock();
}

void Connection::handleReadError(const boost::system::error_code& error)
{
	#ifdef __DEBUG_NET_DETAIL__
	PRINT_ASIO_ERROR("Reading - detail");
	#endif
	if(error == boost::asio::error::operation_aborted){
		//Operation aborted because connection will be closed
		//Do NOT call closeConnection() from here
	}
	else if(error == boost::asio::error::eof){
		//No more to read
		closeConnection();
	}
	else if(error == boost::asio::error::connection_reset ||
			error == boost::asio::error::connection_aborted){
		//Connection closed remotely
		closeConnection();
	}
	else{
		PRINT_ASIO_ERROR("Reading");
		closeConnection();
	}
	m_readError = true;
}

bool Connection::send(OutputMessage_ptr msg)
{
  #ifdef __DEBUG_NET_DETAIL__
	std::cout << "Connection::send init" << std::endl;
  #endif

	m_connectionLock.lock();
	if(m_closeState == CLOSE_STATE_CLOSING || m_writeError){
		m_connectionLock.unlock();
		return false;
	}

	if(m_pendingWrite == 0){
		msg->getProtocol()->onSendMessage(msg);

		TRACK_MESSAGE(msg);

      #ifdef __DEBUG_NET_DETAIL__
		std::cout << "Connection::send " << msg->getMessageLength() << std::endl;
	  #endif
		internalSend(msg);
	}
	else{
	  #ifdef __DEBUG_NET__
		std::cout << "Connection::send Adding to queue " << msg->getMessageLength() << std::endl;
	  #endif
		
		TRACK_MESSAGE(msg);
		OutputMessagePool* outputPool = OutputMessagePool::getInstance();
		outputPool->addToAutoSend(msg);
		// onWriteOperation wakes the dispatcher to send it once the write
		// in flight completes.
		m_hasQueuedOutput = true;
	}
	m_connectionLock.unlock();
	return true;
}

void Connection::internalSend(OutputMessage_ptr msg)
{
	TRACK_MESSAGE(msg);
    m_pendingWrite++;
	boost::asio::async_write(m_socket,
		boost::asio::buffer(msg->getOutputBuffer(), msg->getMessageLength()),
		boost::bind(&Connection::onWriteOperation, this, msg, boost::asio::placeholders::error));
}

uint32_t Connection::getIP() const
{
	//Ip is expressed in network byte order
	boost::system::error_code error;
	const boost::asio::ip::tcp::endpoint endpoint = m_socket.remote_endpoint(error);
	if(!error){
		return htonl(endpoint.address().to_v4().to_ulong());
	}
	else{
		PRINT_ASIO_ERROR("Getting remote ip");
		return 0;
	}
}

void Connection::onWriteOperation(OutputMessage_ptr msg, const boost::system::error_code& error)
{
  #ifdef __DEBUG_NET_DETAIL__
	std::cout << "onWriteOperation" << std::endl;
  #endif

	m_connectionLock.lock();
	m_pendingWrite--;

	TRACK_MESSAGE(msg);
	msg.reset();

	if(error){
		handleWriteError(error);
	}

	if(m_closeState == CLOSE_STATE_CLOSING){
		if(!closingConnection()){
			m_connectionLock.unlock();
		}
		return;
	}

	if(m_hasQueuedOutput && m_pendingWrite == 0){
		m_hasQueuedOutput = false;
		if(!m_writeError){
			// The re-queued message only leaves when the dispatcher next runs
			// OutputMessagePool::sendAll, which it does after every task. On
			// a quiet server the next task can be 100 ms away, so post one.
			// Lock order: the task lock is never held while taking another.
			Dispatcher::getDispatcher().addTask(createTask(
				boost::bind(&OutputMessagePool::sendAll, OutputMessagePool::getInstance())));
		}
	}

	m_connectionLock.unlock();
}

void Connection::handleWriteError(const boost::system::error_code& error)
{
	#ifdef __DEBUG_NET_DETAIL__
	PRINT_ASIO_ERROR("Writing - detail");
	#endif
	if(error == boost::asio::error::operation_aborted){
		//Operation aborted because connection will be closed
		//Do NOT call closeConnection() from here
	}
	else if(error == boost::asio::error::eof){
		//No more to read
		closeConnection();
	}
	else if(error == boost::asio::error::connection_reset ||
			error == boost::asio::error::connection_aborted){
		//Connection closed remotely
		closeConnection();
	}
	else{
		PRINT_ASIO_ERROR("Writting");
		closeConnection();
	}
	m_writeError = true;
}
