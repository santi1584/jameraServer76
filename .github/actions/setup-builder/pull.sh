#!/usr/bin/env bash
set -euo pipefail
image=moby/buildkit@sha256:baf6138eb8c37644800c7c913fba051e840ebb9ba13eaf92d92ef9a1712d0b4c
for attempt in 1 2 3; do
    if docker pull "$image"; then
        break
    fi
    if [ "$attempt" -eq 3 ]; then
        echo "BuildKit image unavailable after three pulls" >&2
        exit 1
    fi
    sleep "$((attempt * 5))"
done
printf 'image=%s\n' "$image" >> "$GITHUB_OUTPUT"
