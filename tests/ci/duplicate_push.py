"""Find an actual PR CI run covering precisely the branch push's source tree."""

import json
import os
import subprocess
import sys
from urllib.parse import urlencode


def covered_by_pull_request(repository, branch, head, api):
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
            if (active or finished) and any(
                ref["number"] == pr["number"] and ref["base"]["sha"] == base
                for ref in run["pull_requests"]
            ):
                return True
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
        covered = covered_by_pull_request(repository, os.environ["GITHUB_REF_NAME"], os.environ["GITHUB_SHA"], api)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f"CI coverage lookup unavailable ({type(error).__name__}). Running all push checks.", file=sys.stderr)
        covered = False
    print("found=" + str(covered).lower())


if __name__ == "__main__":
    main()
