#ifndef OTSERV_PASSWORDHASH_H
#define OTSERV_PASSWORDHASH_H

#include <future>
#include <string>

struct PasswordHashResult {
	enum Status { Verified, Rejected, Failed };
	Status status;
	std::string replacement;
};

enum class PasswordHashOperation { Encode, Verify };

// An invalid future means the bounded worker is at capacity.
std::future<PasswordHashResult> submitPasswordHash(PasswordHashOperation operation,
	std::string password, std::string existing);

#endif
