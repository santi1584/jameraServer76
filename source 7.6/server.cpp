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

#if defined __WINDOWS__ || defined WIN32
#include <winerror.h>
#endif

#include "server.h"
#include "logger.h"
#include "connection.h"
#include "outputmessage.h"
#include "protocol.h"

Server::Server(boost::asio::io_service& service, uint32_t serverip, uint16_t port)
: m_io_service(service), m_drainTimer(service), m_pendingAccept(NULL)
{
	m_isOpen = true;
	m_acceptor = NULL;
	m_listenErrors = 0;
	m_serverIp = serverip;
	m_serverPort = port;
	openListenSocket();
}

Server::~Server()
{
	closeListenSocekt();
}

void Server::accept()
{
	if(!m_isOpen){
		return;
	}

	if(!m_acceptor){
		#ifdef __DEBUG_NET__
		std::cout << "Error: [Server::accept] NULL m_acceptor." << std::endl;
		#endif
		return;
	}
	Connection* connection = ConnectionManager::getInstance()->createConnection(m_io_service);
	m_pendingAccept = connection;

	m_acceptor->async_accept(connection->getHandle(),
		boost::bind(&Server::onAccept, this, connection,
		boost::asio::placeholders::error));
}

void Server::closeListenSocekt()
{
	if(m_acceptor){
		if(m_acceptor->is_open()){
			boost::system::error_code error;
			m_acceptor->close(error);
			if(error){
				PRINT_ASIO_ERROR("Closing listen socket");
			}
		}
		delete m_acceptor;
		m_acceptor = NULL;
	}
}

void Server::openListenSocket()
{
	m_acceptor = new boost::asio::ip::tcp::acceptor(m_io_service,
					boost::asio::ip::tcp::endpoint(
					boost::asio::ip::address(boost::asio::ip::address_v4(m_serverIp)),
					m_serverPort));
	accept();
}

void Server::onAccept(Connection* connection, const boost::system::error_code& error)
{
	m_pendingAccept = NULL;
	if(!m_isOpen){
		delete connection;
		return;
	}
	if(!error){
		// Game traffic is many small writes; don't let Nagle hold them back
		// waiting for the client's (possibly delayed) ACK. A failure to set
		// the option must not refuse the connection, so the error is ignored.
		boost::system::error_code ec;
		connection->getHandle().set_option(boost::asio::ip::tcp::no_delay(true), ec);
		connection->acceptConnection();
		#ifdef __DEBUG_NET_DETAIL__
		std::cout << "accept - OK" << std::endl;
		#endif
		accept();
	}
	else{
		delete connection;
		if(error != boost::asio::error::operation_aborted){
			m_listenErrors++;
			PRINT_ASIO_ERROR("Accepting");
			closeListenSocekt();
			if(m_listenErrors < 100){
				openListenSocket();
			}
			else{
				std::cout << "Error: [Server::onAccept] More than 100 listen errors." << std::endl;
			}
		}
		else{
			#ifdef __DEBUG_NET__
			std::cout << "Error: [Server::onAccept] Operation aborted." << std::endl;
			#endif
		}
	}
}

void Server::stop()
{
	OutputMessagePool::getInstance()->stop();
	m_io_service.post(boost::bind(&Server::onStopServer, this));
}

void Server::onStopServer()
{
	m_isOpen = false;
	closeListenSocekt();
	ConnectionManager::getInstance()->closeAll(m_pendingAccept);
	waitForConnections();
}

void Server::waitForConnections()
{
	if(ConnectionManager::getInstance()->empty() && !Protocol::hasLiveProtocols()){
		Logger::writeConsole(LOGTYPE_EVENT, "[Shutdown] Network stopped [done]");
		m_io_service.stop();
		return;
	}
	m_drainTimer.expires_from_now(boost::posix_time::milliseconds(25));
	m_drainTimer.async_wait(boost::bind(&Server::waitForConnections, this));
}
