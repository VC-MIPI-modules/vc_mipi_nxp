# Release tooling

The release scripts manage local release commits in `meta-vc-mipi` and
`manifest-vc-bsp`. Configure repository paths, branches, recipes and manifest
project paths in [release.json](release.json). Paths are relative to that file;
`RELEASE_CONFIG` can point to another configuration file. Python 3.9+ and Git
are required.

## Commands

Run these commands from the repository root:

```sh
./tools/release.sh create DEV-123 v0.6.0
./tools/release.sh update DEV-123 v0.6.0
./tools/release.sh delete v0.6.0
./tools/release.sh sync
./tools/release.sh show
./tools/release.sh show -v v0.5.0
./tools/release.sh show -b '^vari.*'
./tools/release.sh show -v v0.5.0 -b '^vari.*'
```

`-v`/`--version` selects a release, and `-b`/`--branch-regex` filters the
displayed BSP branches by a regular expression matched against each branch
name. Quote patterns to prevent shell expansion. For backwards compatibility,
`show v0.5.0` and `show 'vari.*'` are also accepted.

## Show output

`show` fetches the configured remotes and displays local and remote branch
commits, ahead/behind counts, and the actual recipe and manifest pins. The
tables show only the first seven characters of each Git hash. Release details
are grouped into a separate table for each BSP branch; shared driver-source
branch status is shown once before those groups.

Each branch table is indented to show the references: `manifest-vc-bsp` points
to the layers, `meta-vc-mipi` contains the `vc_mipi_nxp` and `vc_mipi_core`
recipe pins, and `meta-vc-mipi-test` contains the `v4l2-test` recipe pin.
Separate release-commit rows are omitted when they point to the same commits
as the displayed branch commits; for an older requested version, they remain
visible when that release differs from the current commit.

With a version, the pin table uses matching release commits from the
first-parent history of each branch (including the older v0.5.0 commit message
format). Missing historical commits are shown as `Not found`; current branch
commits are always reported separately. If `test_layer` is configured, `show`
also follows the manifest's test-layer pin and verifies its `v4l2-test` commit
against upstream, without requiring a local checkout. `show` does not change
local branches, working files, or remotes. If a fetch fails, it reports cached
refs where available and exits nonzero.

In a branch table, the repository column shows the hierarchy. The final
`Hash source` column explains what each hash identifies: `branch` is the
current commit of that repository branch; `manifest revision` is the hash
stored in a manifest's `revision` attribute; `SRCREV_*` values are the commits
selected by a Yocto recipe; and `release commit` identifies the commit for the
requested release version. `Local` and `Remote` are read from the local and
fetched remote branches, respectively.

## Synchronization

`sync` fetches all configured release branches from `meta-vc-mipi` and
`manifest-vc-bsp`. After confirmation, it pushes local-only commits and
fast-forwards local branches that are behind. Diverged branches stop the
operation before any push or branch update; no commits are merged, overwritten,
or force-pushed. This includes layer commits pushed from a checkout inside a
Yocto project: `sync` fast-forwards the configured local repository checkout,
not the Yocto project's separate checkout. Both configured repositories must
have clean worktrees.

## Create, update and delete

Before creating or updating a release, manually update, commit and push the
configured BSP documentation in `vc_mipi_nxp`. Each configured `repo init`
must select `refs/tags/<branch>-<version>` (without the leading `v`) and the
configured manifest file. The tool checks the documentation in the NXP commit
selected for each BSP, not in the working tree; selecting an older commit
without the updated documentation fails. The tool does not modify or commit the
documentation, including when a release is deleted.

Create and update prompt for each driver's commit separately for each layer
branch. Enter selects the latest local source-branch commit; a previous commit
can be entered by hash. The recipe source branches must match the configured
source branches. The tool fetches the source branches before selection and
again before publishing; each selection must be reachable from both the
local branch and the freshly fetched remote branch.

Target repositories must be clean and their configured local branches must
already exist. The tool fetches and checks all target branches and stops if
any local branch is behind or diverged. Local-only commits are allowed and
will also be published. Create requires that the new tag does not already
exist locally or remotely.

Update and delete require matching release commits at every branch tip, each
manifest to reference its layer release commit, and each local manifest tag to
point to its manifest release commit. They stop if a release commit or tag
already exists remotely; they do not rewrite or delete published releases.
For an unpublished release, update replaces the local tag and delete removes
it. Update preserves other changes in the release commits; delete removes the
entire release commits.

The tool previews all changes and asks for confirmation before modifying
branches and lightweight manifest tags. It checks remote states again and
performs a dry-run push before making local changes. It then pushes all layer
branches atomically, followed by all manifest branches and new or updated
tags atomically. Exact remote-ref leases prevent overwriting concurrent
changes, and only fast-forward branch updates are allowed. A server must
support atomic pushes and accept the user's credentials.

Atomicity does not extend across repositories, and a dry run cannot guarantee
that a later push will succeed. If a push fails, local changes remain and an
earlier repository push may already have succeeded. Inspect both repositories
and their tags before manually recovering; do not blindly rerun the command.
