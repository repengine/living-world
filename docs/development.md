# Development

Run all commands here. Install the browser once with `cd web && npx playwright install chromium`. Use a temporary LIVING_WORLD_HOME for experiments. Inspect make targets for type, coverage, browser and replay checks. Keep tests independent of subscription accounts. A green fixture verifies only its exercised paths.

Use feature branches off v4/living-world. Merge reviewed commits there, tag accepted stages v4-mNN and use a fresh worktree at an accepted tag for rollback. Never open a newer personal database with an older build.

For release acceptance use [the campaign procedure](acceptance/campaigns.md) separately from the offline suite. Archive the tracked V4 files to an empty directory for a clean install, then run `make setup` and `make ci` there. Check the [verification record](acceptance/results.md) for the client choices and limitations of each run.
