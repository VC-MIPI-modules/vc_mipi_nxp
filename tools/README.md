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

Create and update prompt for each driver's commit separately for each layer
branch. Enter selects the latest local source-branch commit; a previous commit
can be entered by hash. The recipe source branches must match the configured
source branches. Each selection must also be reachable from the configured
remote-tracking branch. Fetch the source repositories first if their
remote-tracking references are stale; create and update do not fetch or verify
the live remote.

Target repositories must be clean and their configured local branches must
already exist. Update and delete require matching release commits at the tip of
every configured branch, and each manifest must reference the corresponding
layer release commit. Update preserves other changes in those release commits;
delete removes the entire release commits. The script previews and asks for
confirmation before changing branches. Create, update, and delete do not push
or fetch and stop when branches need reconciliation. Review all local branches
against their remotes before publishing. Publishing an update or deletion of
an already-pushed release rewrites history and may require a coordinated
force-with-lease.
