def covered_by_pull_request(repository, branch, head, api):
    # Existing CI runs each push independently.
    return False
