# Development

Run all commands here. Install the browser once with `cd web && npx playwright install chromium`. Use a temporary LIVING_WORLD_HOME for experiments. Inspect make targets for type, coverage, browser and replay checks. Keep tests independent of subscription accounts. A green fixture verifies only its exercised paths.

Use feature branches off v4/living-world. Merge reviewed commits there, tag accepted stages v4-mNN and use a fresh worktree at an accepted tag for rollback. Never open a newer personal database with an older build.
