# AGENTS.md

Omarchy shell plugin (`io.github.filipechagas.obsbot-tiny2`): a Quickshell bar
widget and background service backed by a pure-stdlib Python V4L2 + UVC
Extension Unit bridge (`backend/`) for controlling OBSBOT Tiny 2 (`3564:fef8`)
webcams.

## Checks

Run both check scripts before every commit or release:

- `tests/check.sh` — local full suite: `omarchy plugin validate .`, Qt 6 QML
  syntax/lint check (`qmllint`), and `tests/ci.sh`.
- `tests/ci.sh [version]` — CI-portable subset: marketplace manifest contract,
  required root files (`README.md`, `LICENSE`, `preview.png`, `CHANGELOG.md`,
  `AGENTS.md`), matching `CHANGELOG.md` section, symlink guard, and Python unit
  tests (`tests/python`).

## Live testing

Copy the plugin into `~/.config/omarchy/plugins/io.github.filipechagas.obsbot-tiny2`
(never symlink — `omarchy plugin validate` rejects symlinks) or install via git:

```bash
omarchy plugin add https://github.com/filipechagas/omarchy-obsbot-tiny-2.git --enable
```

After editing QML or backend files in a local checkout copied into
`~/.config/omarchy/plugins/io.github.filipechagas.obsbot-tiny2`, `omarchy-shell`
hot-reloads automatically; run `omarchy restart shell` if a reload does not pick
up a change.

## Preview screenshot (`preview.png`)

The root `preview.png` is used both in `README.md` and as the listing card image
on <https://plugins.omarchy.org>.

- Keep `preview.png` at the repository root (PNG, under 50 MB and 40 MP).
- Render it from `Panel.qml` against the Omarchy shell theme using deterministic,
  privacy-safe fixture data (never real hostnames or personal data).
- Regenerate `preview.png` whenever the main panel layout or controls change
  significantly, and visually inspect it before committing.

## Creating a release

1. Add a `## <version>` section (exact `MAJOR.MINOR.PATCH`, no `v` prefix) to
   `CHANGELOG.md` describing the changes — its body becomes the GitHub release
   notes. Commit your changes and push to `main`.
2. Run `scripts/release.sh <version>`. It:
   - Verifies `main` is clean, synced with `origin/main`, and the tag does not exist.
   - Updates `"version"` in `manifest.json` if needed.
   - Runs `tests/check.sh` and `tests/ci.sh <version>`.
   - Commits the version bump (if modified), creates an annotated `v<version>`
     tag, and pushes `main` and `refs/tags/v<version>` atomically.
   - Prints the full 40-character release commit SHA and a prefilled marketplace
     verification link.
3. Wait for the `CI` and `Release` workflows to finish green:
   ```bash
   gh run list --workflow ci.yml
   gh run list --workflow release.yml
   ```
   The `Release` workflow re-runs `tests/ci.sh` for the tagged version and
   creates the GitHub release from the matching `CHANGELOG.md` section.
4. If the user has the git-installed plugin, update it locally with:
   ```bash
   omarchy plugin update io.github.filipechagas.obsbot-tiny2 --yes
   omarchy restart shell
   ```
5. Never rewrite or delete a pushed tag; if a release has a problem, fix it on
   `main` and cut the next patch version.

## Omarchy plugin marketplace (`omacom/omarchy-plugin-marketplace`)

Listings at <https://plugins.omarchy.org> are pinned to an exact 40-character
commit SHA and managed through GitHub issues on
`omacom/omarchy-plugin-marketplace`. Always read the current upstream
`SUBMISSION.md` and issue templates before submitting, as form fields and
automation rules can evolve:

- <https://github.com/omacom/omarchy-plugin-marketplace/blob/main/SUBMISSION.md>
- <https://github.com/omacom/omarchy-plugin-marketplace/blob/main/.github/ISSUE_TEMPLATE/submit-plugin.yml>
- <https://github.com/omacom/omarchy-plugin-marketplace/blob/main/.github/ISSUE_TEMPLATE/verify-plugin.yml>

### First-time plugin submission

Submit a new listing using the `[Plugin]: OBSBOT Tiny 2` issue format (all six
headings in exact order, one allowed category, 1–3 allowed tags, and all five
checklist statements checked):

```markdown
### Repository URL

https://github.com/filipechagas/omarchy-obsbot-tiny-2

### Category

Hardware

### Tags

bar, media, quickshell

### Suggest a missing tag

_No response_

### Maintainer notes

Zero external dependencies or manual setup: uses host Python 3 standard library (`ctypes` + `fcntl`) over standard `uaccess`-accessible `/dev/video*` nodes via V4L2 and `UVCIOC_CTRL_QUERY`, without touching the video or audio stream.

### Submission checklist

- [x] The repository is public and contains installation and removal instructions.
- [x] I have documented the plugin license and any external dependencies.
- [x] I confirm that I own or have permission to submit this plugin and its preview assets.
- [x] The plugin does not overwrite user configuration without explicit consent.
- [x] I understand that approval is for listing and is not a security review.
```

Show the completed title and body to the owner and confirm every checklist item
before creating the issue:

```bash
gh issue create \
  --repo omacom/omarchy-plugin-marketplace \
  --title "[Plugin]: OBSBOT Tiny 2" \
  --body-file /tmp/omarchy-plugin-submission.md
```

### Updating the listing for new releases (`[Verify]`)

After the plugin is listed and a new `vX.Y.Z` release is green on `main`, submit
a **Plugin verification** issue targeting the exact 40-character commit SHA of
the released `main` `HEAD` (never a branch or tag name).

Check for an existing open verification issue first; if one exists for an older
commit, edit its title and body with the new SHA (editing retriggers validation)
rather than opening a duplicate.

Create an issue titled `[Verify]: OBSBOT Tiny 2 X.Y.Z` with these exact headings
and order (put release notes or CI links in a separate comment, not in the body,
because extra headings fail validation):

```markdown
### Verification action

Verify and publish a newer upstream commit

### Plugin ID

io.github.filipechagas.obsbot-tiny2

### Repository URL

https://github.com/filipechagas/omarchy-obsbot-tiny-2

### Target commit

FULL_40_CHARACTER_RELEASE_COMMIT_SHA

### Verification acknowledgment

- [x] I understand that only the exact target commit can become a verified marketplace snapshot and that verification is not a security audit.

### Standard installation acknowledgment

- [x] I confirm that this listed root plugin supports the standard Omarchy installation path and does not require manual setup.
```

Show the completed issue to the owner for approval, then submit:

```bash
gh issue create \
  --repo omacom/omarchy-plugin-marketplace \
  --title "[Verify]: OBSBOT Tiny 2 X.Y.Z" \
  --body-file /tmp/omarchy-plugin-verify.md
```

Watch the bot's validation and Automated Security Baseline comments. Wait for
checks to settle; publication requires a maintainer to apply
`approved-and-verified`.

### Keep the repository listable

- `manifest.json` `id` (`io.github.filipechagas.obsbot-tiny2`) is permanent;
  never rename it.
- Keep root `manifest.json`, `README.md` (with Install, Update, and Remove
  sections), `LICENSE`, `CHANGELOG.md`, `AGENTS.md`, and `preview.png` in place.
- Do not add symlinks inside the repository (`omarchy plugin validate .` rejects
  symlinks).
