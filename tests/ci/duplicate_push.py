"""Find an actual PR CI run covering precisely the branch push's source tree."""

import json
import os
import subprocess
import sys
import time
from urllib.parse import urlencode


def covered_by_pull_request(repository, branch, head, api, wait=None):
    owner = repository.split("/")[0]
    pulls = api("pulls", state="open", head=f"{owner}:{branch}")
    for pr in pulls:
        source = pr["head"]
        merge = pr.get("merge_commit_sha")
        if (pr["state"] != "open" or not merge or source["sha"] != head
                or source["ref"] != branch or source["repo"]["full_name"] != repository):
            continue
        base = pr["base"]["sha"]
        merged = api("git/commits/" + merge)
        if [p["sha"] for p in merged["parents"]] != [base, head]:
            continue
        if merged["tree"]["sha"] != api("git/commits/" + head)["tree"]["sha"]:
            continue
        runs = api("actions/workflows/ci.yml/runs", event="pull_request", head_sha=head)
        for run in runs["workflow_runs"]:
            if run["event"] != "pull_request" or run["head_sha"] != head:
                continue
            active = run["status"] in {"queued", "in_progress"}
            finished = run["status"] == "completed" and run["conclusion"] in {"success", "failure"}
            linked = any(ref["number"] == pr["number"] for ref in run["pull_requests"])
            if not ((active or finished) and linked):
                continue
            # The REST run's PR base is live metadata and can change after
            # execution. The job name is evaluated from that event's own SHA.
            for attempt in range(5):
                jobs = api(f"actions/runs/{run['id']}/jobs", per_page=100)["jobs"]
                matching = [job for job in jobs if job["name"] == f"CI integration commit {merge}"]
                # GitHub assigns the event-specific job name before allocating
                # a runner. Every PR suite requires that exact checkout to pass.
                if any(job["conclusion"] == "success" or
                       (active and job.get("status") in {"queued", "in_progress"} and not job["conclusion"])
                       for job in matching):
                    return True
                if (not active or not wait or attempt == 4 or
                    any(job["conclusion"] for job in matching) or
                    any(job["name"].startswith("CI integration commit ") for job in jobs if job not in matching)):
                    break
                wait(3)
    return False


def main():
    repository = os.environ["GITHUB_REPOSITORY"]

    def api(path, **params):
        url = f"repos/{repository}/{path}"
        if params:
            url += "?" + urlencode(params)
        reply = subprocess.run(["gh", "api", url], check=True, capture_output=True, timeout=8)
        return json.loads(reply.stdout)

    try:
        covered = covered_by_pull_request(repository, os.environ["GITHUB_REF_NAME"], os.environ["GITHUB_SHA"], api, time.sleep)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"CI coverage lookup unavailable ({type(error).__name__}). Running all push checks.", file=sys.stderr)
        covered = False
    print("found=" + str(covered).lower())


if __name__ == "__main__":
    main()
