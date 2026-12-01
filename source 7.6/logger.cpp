//////////////////////////////////////////////////////////////////////
// OpenTibia - an opensource roleplaying game
//////////////////////////////////////////////////////////////////////
// Logger class - captures everything that happens on the server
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

#include "logger.h"
#include <boost/date_time/posix_time/posix_time.hpp>
#include <mutex>
#include <iostream>
#include "tools.h"
/*
void Logger::logMessage(std::string channel, eLogType type, int level,
			std::string message, std::string func,
			int line, std::string file)
{
	std::string sType;
	switch(type){
	case LOGTYPE_ERROR:
			sType = "error";
			break;
	case LOGTYPE_EVENT:
			sType = "event";
			break;
	case LOGTYPE_WARNING:
			sType = "warning";
}
	std::cout << "Channel: " << channel << std::endl;
	std::cout << "Type: " << sType << std::endl;
	std::cout << "Level: " << level << std::endl;
	std::cout << "Message: " << message << std::endl;
	std::cout << "Func: " << func << std::endl; 
	std::cout << "Line: " << line << std::endl; 
	std::cout << "File: " << file << std::endl; 
}
*/

void Logger::writeConsole(eLogType type, const std::string& message)
{
    const char* level = "INFO";
    if(type == LOGTYPE_WARNING)
        level = "WARN";
    else if(type == LOGTYPE_ERROR)
        level = "ERROR";
    const std::string stamp = boost::posix_time::to_iso_extended_string(
        boost::posix_time::second_clock::universal_time());
    const std::string line = stamp + "Z [" + level + "] " + message + "\n";
    std::ostream& stream = type == LOGTYPE_EVENT ? std::cout : std::cerr;
    static std::mutex consoleMutex;
    std::lock_guard<std::mutex> guard(consoleMutex);
    stream.write(line.data(), line.size());
    stream.flush();
}

Logger::Logger()
{
	m_file = fopen("otlog.txt", "a");
}

Logger::~Logger()
{
	if(m_file){
		fclose(m_file);
	}
}

void Logger::logMessage(const char* channel, eLogType type, int level, std::string message, const char* func)
{
	//TODO: decide if should be saved or not depending on channel type and level
	// if should be save decide where and how
	
	//write timestamp of the event
	char buffer[32];
	time_t tmp = time(NULL);
	formatDate(tmp, buffer);
	fprintf(m_file, "%s", buffer);
	//write channel generating the message
	if(channel){
		fprintf(m_file, " [%s] ", channel);
	}

	//write message type
	const char* type_str;
	switch(type){
	case LOGTYPE_EVENT:
		type_str = "event";
		break;
	case LOGTYPE_WARNING:
		type_str = "warning";
		break;
	case LOGTYPE_ERROR:
		type_str = "ERROR";
		break;
	default:
		type_str = "???";
		break;
	}
	fprintf(m_file, " %s:", type_str);
	//write the message
	fprintf(m_file, " %s\n", message.c_str());

	fflush(m_file);
}
