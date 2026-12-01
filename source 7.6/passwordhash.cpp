#include "passwordhash.h"

#include <sodium.h>

#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>

namespace {
using Job = std::packaged_task<PasswordHashResult()>;

class PasswordWorker {
public:
	PasswordWorker() : worker(&PasswordWorker::run, this) {}
	~PasswordWorker()
	{
		{
			std::lock_guard<std::mutex> lock(mutex);
			stopping = true;
		}
		available.notify_one();
		worker.join();
	}

	std::future<PasswordHashResult> submit(Job job)
	{
		std::lock_guard<std::mutex> lock(mutex);
		if(stopping || jobs.size() >= 8)
			return {};

		auto result = job.get_future();
		jobs.push_back(std::move(job));
		available.notify_one();
		return result;
	}

private:
	void run()
	{
		for(;;){
			Job job;
			{
				std::unique_lock<std::mutex> lock(mutex);
				available.wait(lock, [this]{ return stopping || !jobs.empty(); });
				if(jobs.empty())
					return;
				job = std::move(jobs.front());
				jobs.pop_front();
			}
			job();
		}
	}
	std::mutex mutex;
	std::condition_variable available;
	std::deque<Job> jobs;
	bool stopping = false;
	std::thread worker;
};

PasswordHashResult hashPassword(PasswordHashOperation operation, const std::string& password, const std::string& existing)
{
	if(sodium_init() < 0)
		return {PasswordHashResult::Failed, {}};
	const unsigned long long ops = 2;
	const size_t memory = 64U * 1024 * 1024;
	if(operation == PasswordHashOperation::Verify){
		// Scheme 1 stores only this bounded Argon2id profile. Validate it
		// before allowing a damaged database encoding to select the work cost.
		static const char prefix[] = "$argon2id$v=19$m=65536,t=2,p=1$";
		const size_t saltEnd = sizeof(prefix) - 1 + 22;
		if(existing.size() != saltEnd + 1 + 43 || existing[saltEnd] != '$' ||
			existing.compare(0, sizeof(prefix) - 1, prefix) || existing.find('\0') != std::string::npos ||
			crypto_pwhash_str_needs_rehash(existing.c_str(), ops, memory) != 0)
			return {PasswordHashResult::Rejected, {}};
		bool verified = crypto_pwhash_str_verify(existing.c_str(), password.data(), password.size()) == 0;
		return {verified ? PasswordHashResult::Verified : PasswordHashResult::Rejected, {}};
	}
	char result[crypto_pwhash_STRBYTES];
	if(crypto_pwhash_str_alg(result, password.data(), password.size(), ops, memory,
			crypto_pwhash_ALG_ARGON2ID13) != 0)
		return {PasswordHashResult::Failed, {}};
	return {PasswordHashResult::Verified, result};
}
}

std::future<PasswordHashResult> submitPasswordHash(PasswordHashOperation operation, std::string password, std::string existing)
{
	static PasswordWorker worker;
	return worker.submit(Job([operation, password = std::move(password), existing = std::move(existing)]() mutable {
		auto result = hashPassword(operation, password, existing);
		if(!password.empty())
			sodium_memzero(&password[0], password.size());
		return result;
	}));
}
