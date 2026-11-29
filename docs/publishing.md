# Publishing to GitHub

The repo is already laid out for GitHub. Nothing here has been run for you.

The README and `.claude-plugin/marketplace.json` already point at
`pranitmalhotra/film-reel-banner`.

1. **Create the repo and push:**
   ```bash
   git add . && git commit -m "film-reel-banner 1.2.0"
   gh repo create pranitmalhotra/film-reel-banner --public --source . --push
   ```
   CI (`.github/workflows/ci.yml`) then runs the tests on every push.
2. **Cut a release.** The tag must match `version` in `.claude-plugin/plugin.json`
   (the workflow checks):
   ```bash
   git tag v1.2.0 && git push --tags
   ```
   `release.yml` builds `film-reel-banner.zip` and attaches it to the release. That is
   the file Claude app users upload.
3. **Check the three install paths** on a machine that isn't yours:
   ```bash
   npx skills add pranitmalhotra/film-reel-banner --list
   ```
   and in Claude Code `/plugin marketplace add pranitmalhotra/film-reel-banner`.
4. **Optional:** add the topics `agent-skills` and `claude-code`, and pin the README
   preview image as the social preview.

## How updates reach people

Pushing to GitHub is not enough on its own:

- **A new `version` is what counts.** Claude Code and Cowork hand users a new copy only when the plugin's version changes. Commits pushed under an unchanged `version` reach nobody.
- **Users pull updates.** In Claude Code, auto-update is off by default for third-party marketplaces, so each user turns it on (`/plugin` → Marketplaces → Enable auto-update) or runs `/plugin marketplace update film-reel-banner`. In Cowork they use **Check for updates** or **Sync automatically**. The README's "Updating" section tells them how.
- **Zip uploads never update.** The tagged release exists for people who can't use a marketplace.
- **Team or Enterprise:** an organization owner can sync the repo from Organization settings → Plugins & skills, and it re-syncs on each push or merged PR. That route needs a private or internal repo on github.com, so it is a separate setup from the public one.

Keep `version` explicit. Leaving it out would make every commit an update, including half-finished ones that would land in people's daily banner automation.

## Releasing a change

Bump `VERSION` in `scripts/reel.py`, `version` in `.claude-plugin/plugin.json` and
`metadata.version` in `SKILL.md` (a test fails if the first two disagree), add a line
to `CHANGELOG.md`, then tag.
