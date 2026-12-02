# Working on jameraServer76

Read README.md, docker/README.md, tests/integration/README.md,
docs/protocol/npc-shop.md and overrides/README.md before changing the server.
Check the current remote master, its latest CI run, related issues and recent
merged pull requests. Preserve existing local edits by using a fresh worktree.

## What goes where

Edit maintained C++ in `source 7.6/` and scripts and data in `data/`.
Check for an existing file at the same relative path under `overrides/source/`
or `overrides/data/`. Docker copies that file over the original, so edit the
overlay when one exists. List compiled C++ sources in `source 7.6/Makefile.am`.

## Compatibility and saved games

- Keep existing saves loadable. Use additive, ordered migrations with a backup
  first, and exercise the upgrade on a disposable database seeded from
  `ot_teste3.sql`. MariaDB imports the seed only on first boot. Supply a
  migration that can run against an existing volume. Use synthetic test accounts and keep private information
  out of source, fixtures, logs and public reports.
- Keep stock Tibia 7.6 clients working. Gate protocol extensions behind a
  config option. Check opcode use in both directions and document the wire
  layout and client behavior in `docs/protocol/`. Record the format and option
  on the matching client issue when the server feature lands.
- Preserve game rules and balance unless fixing a demonstrated defect. The
  owner decides changes to player-facing or storage defaults and feature
  removals. When a decision needs the owner, label the issue `question`,
  document the evidence, options and recommendation, link any draft PR, and
  continue with other work. The owner rebuilds and deploys manually.

## Changes and verification

1. Check for an existing issue before filing one. Describe the problem,
   cause or context, proposal and how to test it. Use one issue and a branch
   from fresh master per PR. Split larger changes into buildable increments.
2. Observe the regression on old code first. Use a real wire-level integration
   test for player-visible changes. Extend `tests/integration/tibia76.py` as
   needed. If reproduction fails, record the attempts and add a diagnostic.
   Measure performance with the same harness before and after the change.
3. Check Docker, CPU architecture and available memory. The game builds natively on
   amd64 and arm64. The full world needs about 2.6 GiB per server. Use the test
   Compose stack with its own project and port. The dev database may hold
   games in progress. Run the image build, `tests/run-lua-tests.sh`,
   `tests/test-db-backup.sh` and `tests/run-integration-tests.sh`, plus the
   sanitizer suite once available. Use CI for gates the host cannot run and
   report the limitation. Preserve the existing test assertions.
4. Include Changes, Checks on the patch, Tests with numbers, What is not
   verified, and the upgrade-note line in each PR. Record options, migrations
   and behavior changes that matter when the owner rebuilds. For example,
   `Upgrade note: No operator action required.`
5. Have a fresh reviewer check the diff against the issue. For saving, login,
   database or network changes, have a second independent reviewer check for
   data loss, corruption and crashes. Reply to every PR review comment and
   thread, including outdated ones. Give the fixing commit SHA and change, or
   explain why the feedback is invalid, out of scope, conflicting or deferred.
6. Squash-merge after all gates pass. While master is red, prioritize its
   repair. Wait for master CI before the next merge. Revert first if a merge
   breaks master.
