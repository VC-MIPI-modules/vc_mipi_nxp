#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("release.sh")
BRANCHES = ("first", "second")


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout.strip()


def init_repo(path):
    path.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    git(path, "config", "user.name", "Release Test")
    git(path, "config", "user.email", "release-test@example.invalid")


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sources = {}
        self.hashes = {}
        for name in ("vc_mipi_nxp", "vc_mipi_core"):
            repo = self.root / name
            init_repo(repo)
            (repo / "source").write_text("one\n")
            if name == "vc_mipi_nxp":
                (repo / "bsp.md").write_text("\n".join(
                    f"$ repo init -u https://example/manifest-vc-bsp.git -b refs/tags/{branch}-1.2.3 -m default.xml"
                    for branch in BRANCHES
                ) + "\n")
                git(repo, "add", "bsp.md")
            git(repo, "add", "source")
            git(repo, "commit", "-qm", "first source")
            first = git(repo, "rev-parse", "HEAD")
            (repo / "source").write_text("two\n")
            git(repo, "commit", "-qam", "second source")
            last = git(repo, "rev-parse", "HEAD")
            git(repo, "update-ref", "refs/remotes/origin/main", last)
            self.sources[name] = repo
            self.hashes[name] = (first, last)
            self.publish_fixture(repo)

        self.layer = self.root / "layer"
        self.manifest = self.root / "manifest"
        init_repo(self.layer)
        init_repo(self.manifest)
        (self.layer / "recipe.bbappend").write_text(
            '\nSRC_URI += " \\\n'
            '  git://example/nxp;branch=main;name=vc_mipi_nxp \\\n'
            '  git://example/core;branch=main;name=vc_mipi_core \\\n'
            '"\n'
            'SRCREV_vc_mipi_nxp = "${AUTOREV}"\n'
            'SRCREV_vc_mipi_core = "${AUTOREV}"\n\n'
        )
        (self.manifest / "default.xml").write_text(
            '<manifest>\n'
            '  <project name="meta-vc-mipi" path="layers/meta-vc-mipi" revision="main"/>\n'
            '  <project name="meta-vc-mipi" path="layers/meta-vc-mipi-test" revision="test"/>\n'
            '</manifest>\n'
        )
        for repo, filename in ((self.layer, "recipe.bbappend"), (self.manifest, "default.xml")):
            git(repo, "add", filename)
            git(repo, "commit", "-qm", "initial")
            for branch in BRANCHES:
                git(repo, "branch", branch)
            git(repo, "switch", "-q", "first")
        self.config = self.root / "release.json"
        self.config.write_text(json.dumps({
            "sources": {name: {"path": name, "branch": "main", "remote": "origin"} for name in self.sources},
            "layer": "layer",
            "manifest": "manifest",
            "branches": [
                {"name": name, "recipe": "recipe.bbappend", "manifest": "default.xml",
                 "project_path": "layers/meta-vc-mipi", "documentation": "bsp.md"} for name in BRANCHES
            ],
        }))

    def run_release(self, args, answers="", success=True):
        env = os.environ.copy()
        env["RELEASE_CONFIG"] = str(self.config)
        result = subprocess.run([str(SCRIPT), *args], input=answers, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        if success:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_create_update_delete_and_per_branch_selection(self):
        remotes = {repo: self.publish_fixture(repo) for repo in (self.layer, self.manifest)}
        old = {repo: {branch: git(repo, "rev-parse", branch) for branch in BRANCHES}
               for repo in (self.layer, self.manifest)}
        first_nxp = self.hashes["vc_mipi_nxp"][0]
        self.run_release(["create", "DEV-123", "v1.2.3"], f"\n\n{first_nxp}\n\nyes\n")
        for branch in BRANCHES:
            layer_head = git(self.layer, "rev-parse", branch)
            recipe = git(self.layer, "show", f"{branch}:recipe.bbappend")
            nxp = self.hashes["vc_mipi_nxp"][1 if branch == "first" else 0]
            self.assertIn(f'SRCREV_vc_mipi_nxp = "{nxp}"', recipe)
            self.assertIn(self.hashes["vc_mipi_core"][1], recipe)
            xml = git(self.manifest, "show", f"{branch}:default.xml")
            self.assertIn(f'revision="{layer_head}"', xml)
            self.assertIn('path="layers/meta-vc-mipi-test" revision="test"', xml)
            self.assertEqual(git(self.layer, "show", "-s", "--format=%s", branch),
                             "DEV-123 Update commit hashes for v1.2.3")
            self.assertEqual(git(remotes[self.manifest], "rev-parse", f"refs/tags/{branch}-1.2.3"),
                             git(self.manifest, "rev-parse", branch))
            self.assertEqual(git(self.manifest, "rev-parse", f"refs/tags/{branch}-1.2.3"),
                             git(self.manifest, "rev-parse", branch))
            self.assertEqual(git(remotes[self.layer], "rev-parse", branch), layer_head)
        self.assertTrue((self.layer / "recipe.bbappend").read_text().startswith("\n"))
        self.assertTrue((self.layer / "recipe.bbappend").read_text().endswith("\n\n"))

        for action in (["update", "DEV-456", "v1.2.3"], ["delete", "v1.2.3"]):
            result = self.run_release(action, success=False)
            self.assertIn("already published", result.stderr)
        self.unpublish_release(remotes, old)
        self.run_release(["update", "DEV-456", "v1.2.3"], "\n\n\n\nyes\n")
        for branch in BRANCHES:
            self.assertEqual(git(self.layer, "show", "-s", "--format=%s", branch),
                             "DEV-456 Update commit hashes for v1.2.3")
            self.assertEqual(git(self.manifest, "show", "-s", "--format=%s", branch),
                             "DEV-456 Update commit hashes for v1.2.3")
            self.assertIn(git(self.layer, "rev-parse", branch),
                          git(self.manifest, "show", f"{branch}:default.xml"))
            self.assertEqual(git(remotes[self.manifest], "rev-parse", f"refs/tags/{branch}-1.2.3"),
                             git(self.manifest, "rev-parse", branch))
            self.assertEqual(git(self.manifest, "rev-parse", f"refs/tags/{branch}-1.2.3"),
                             git(self.manifest, "rev-parse", branch))
        self.unpublish_release(remotes, old)
        self.run_release(["delete", "v1.2.3"], "yes\n")
        for repo in old:
            for branch in BRANCHES:
                self.assertEqual(git(repo, "rev-parse", branch), old[repo][branch])
            self.assertEqual(git(repo, "status", "--porcelain"), "")
        self.assertEqual(git(self.manifest, "tag", "--list", "*-1.2.3"), "")

    def unpublish_release(self, remotes, old):
        for repo, remote in remotes.items():
            for branch in BRANCHES:
                git(remote, "update-ref", f"refs/heads/{branch}", old[repo][branch])
                if repo == self.manifest:
                    git(remote, "update-ref", "-d", f"refs/tags/{branch}-1.2.3")

    def test_invalid_release_is_rejected_before_any_branch_changes(self):
        for repo in (self.layer, self.manifest):
            self.publish_fixture(repo)
        self.run_release(["create", "DEV-123", "v1.2.3"], "\n\n\n\nyes\n")
        git(self.manifest, "switch", "-q", "second")
        (self.manifest / "other").write_text("later\n")
        git(self.manifest, "add", "other")
        git(self.manifest, "commit", "-qm", "later change")
        before = {repo: [git(repo, "rev-parse", branch) for branch in BRANCHES]
                  for repo in (self.layer, self.manifest)}
        result = self.run_release(["delete", "v1.2.3"], success=False)
        self.assertIn("HEAD is not the release commit", result.stderr)
        for repo in before:
            self.assertEqual([git(repo, "rev-parse", branch) for branch in BRANCHES], before[repo])

    def test_update_preserves_other_release_changes(self):
        remotes = {repo: self.publish_fixture(repo) for repo in (self.layer, self.manifest)}
        old = {repo: {branch: git(repo, "rev-parse", branch) for branch in BRANCHES}
               for repo in remotes}
        self.run_release(["create", "DEV-123", "v1.2.3"], "\n\n\n\nyes\n")
        self.unpublish_release(remotes, old)
        for repo in (self.layer, self.manifest):
            git(repo, "switch", "-q", "first")
            (repo / "extra").write_text("keep this\n")
            git(repo, "add", "extra")
            git(repo, "commit", "--amend", "--no-edit", "-q")
        # Amending the layer changed its hash, so update the manifest to match.
        layer_head = git(self.layer, "rev-parse", "first")
        xml = (self.manifest / "default.xml").read_text()
        import re
        xml = re.sub(r'(path="layers/meta-vc-mipi" revision=")[^"]+', r'\g<1>' + layer_head, xml)
        (self.manifest / "default.xml").write_text(xml)
        git(self.manifest, "add", "default.xml")
        git(self.manifest, "commit", "--amend", "--no-edit", "-q")
        git(self.manifest, "tag", "-f", "first-1.2.3", "first")
        self.run_release(["update", "DEV-456", "v1.2.3"], "\n\n\n\nyes\n")
        for repo in (self.layer, self.manifest):
            self.assertEqual(git(repo, "show", "first:extra"), "keep this")

    def test_recipe_branch_mismatch_aborts_before_changes(self):
        for repo in (self.layer, self.manifest):
            self.publish_fixture(repo)
        git(self.layer, "switch", "-q", "second")
        recipe = self.layer / "recipe.bbappend"
        recipe.write_text(recipe.read_text().replace("branch=main;name=vc_mipi_core", "branch=other;name=vc_mipi_core"))
        git(self.layer, "commit", "-qam", "change source branch")
        before = git(self.layer, "rev-parse", "first")
        result = self.run_release(["create", "DEV-123", "v1.2.3"], success=False)
        self.assertIn("Recipe branch for vc_mipi_core", result.stderr)
        self.assertEqual(git(self.layer, "rev-parse", "first"), before)

    def test_selected_commit_must_contain_matching_documentation(self):
        remotes = {repo: self.publish_fixture(repo) for repo in (self.layer, self.manifest)}
        nxp = self.sources["vc_mipi_nxp"]
        doc = nxp / "bsp.md"
        doc.write_text(doc.read_text().replace("first-1.2.3", "first-1.2.2"))
        git(nxp, "commit", "-qam", "old documentation")
        stale = git(nxp, "rev-parse", "HEAD")
        doc.write_text(doc.read_text().replace("first-1.2.2", "first-1.2.3"))
        git(nxp, "commit", "-qam", "update documentation")
        git(nxp, "push", "-q", "origin", "main")
        before = {repo: git(repo, "rev-parse", "first") for repo in remotes}
        result = self.run_release(["create", "DEV-123", "v1.2.3"], f"{stale}\n\n", success=False)
        self.assertIn("must contain exactly one repo init", result.stderr)
        for repo, remote in remotes.items():
            self.assertEqual(git(repo, "rev-parse", "first"), before[repo])
            self.assertEqual(git(remote, "rev-parse", "first"), before[repo])
        self.assertEqual(git(self.manifest, "tag", "--list"), "")

    def test_remote_tag_collision_aborts_without_local_changes(self):
        remotes = {repo: self.publish_fixture(repo) for repo in (self.layer, self.manifest)}
        old = git(self.manifest, "rev-parse", "first")
        git(remotes[self.manifest], "update-ref", "refs/tags/first-1.2.3", old)
        result = self.run_release(["create", "DEV-123", "v1.2.3"], success=False)
        self.assertIn("remote tag refs/tags/first-1.2.3 already exists", result.stderr)
        self.assertEqual(git(self.manifest, "rev-parse", "first"), old)
        self.assertEqual(git(self.manifest, "tag", "--list"), "")

    def test_push_preflight_failure_leaves_branches_and_tags_unchanged(self):
        remotes = {repo: self.publish_fixture(repo) for repo in (self.layer, self.manifest)}
        old = {repo: git(repo, "rev-parse", "first") for repo in remotes}
        hook = self.manifest / ".git/hooks/pre-push"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result = self.run_release(["create", "DEV-123", "v1.2.3"],
                                  "\n\n\n\nyes\n", success=False)
        self.assertIn("Git failed", result.stderr)
        for repo, remote in remotes.items():
            self.assertEqual(git(repo, "rev-parse", "first"), old[repo])
            self.assertEqual(git(remote, "rev-parse", "first"), old[repo])
        self.assertEqual(git(self.manifest, "tag", "--list"), "")

    def test_failed_manifest_push_reports_partial_publication(self):
        remotes = {repo: self.publish_fixture(repo) for repo in (self.layer, self.manifest)}
        old_manifest = git(self.manifest, "rev-parse", "first")
        hook = remotes[self.manifest] / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        result = self.run_release(["create", "DEV-123", "v1.2.3"],
                                  "\n\n\n\nyes\n", success=False)
        self.assertIn("successful remote pushes: layer", result.stderr)
        self.assertEqual(git(remotes[self.layer], "rev-parse", "first"),
                         git(self.layer, "rev-parse", "first"))
        self.assertEqual(git(remotes[self.manifest], "rev-parse", "first"), old_manifest)
        self.assertEqual(git(remotes[self.manifest], "tag", "--list"), "")

    def publish_fixture(self, repo):
        remote = self.root / (repo.name + "-remote.git")
        git(repo, "clone", "--bare", "--quiet", ".", str(remote))
        git(repo, "remote", "add", "origin", str(remote))
        return remote

    def clone_remote(self, remote, name):
        worktree = self.root / name
        subprocess.run(["git", "clone", "--quiet", str(remote), str(worktree)], check=True)
        git(worktree, "config", "user.name", "Release Test")
        git(worktree, "config", "user.email", "release-test@example.invalid")
        return worktree

    def test_create_rejects_stale_remote_divergence_and_behind_branches(self):
        self.publish_fixture(self.layer)
        remote = self.publish_fixture(self.manifest)
        git(self.manifest, "fetch", "-q", "origin")
        git(self.manifest, "commit", "--allow-empty", "-qm", "local change")
        before = {repo: [git(repo, "rev-parse", branch) for branch in BRANCHES]
                  for repo in (self.layer, self.manifest)}
        other = self.clone_remote(remote, "create-remote-worktree")
        git(other, "switch", "-q", "first")
        git(other, "commit", "--allow-empty", "-qm", "remote change")
        git(other, "push", "-q", "origin", "first")
        git(other, "switch", "-q", "second")
        git(other, "commit", "--allow-empty", "-qm", "remote only change")
        git(other, "push", "-q", "origin", "second")

        result = self.run_release(["create", "DEV-123", "v1.2.3"], success=False)
        self.assertIn("[first] is diverged", result.stderr)
        self.assertNotIn("Select vc_mipi", result.stdout)
        for repo in before:
            self.assertEqual([git(repo, "rev-parse", branch) for branch in BRANCHES], before[repo])

        git(self.manifest, "push", "--force-with-lease=refs/heads/first:" +
            git(other, "rev-parse", "first"), "origin", "first")
        result = self.run_release(["create", "DEV-123", "v1.2.3"], success=False)
        self.assertIn("[second] is behind", result.stderr)
        self.assertNotIn("Select vc_mipi", result.stdout)

    def report_row(self, result, branch, project):
        section = result.stdout.split(f"Branch: {branch}", 1)[1]
        labels = {
            "manifest-vc-bsp": ("manifest-vc-bsp", "branch"),
            "Manifest commit": ("Manifest commit", "release commit"),
            "Manifest layer pin": ("meta-vc-mipi", "manifest revision"),
            "meta-vc-mipi": ("meta-vc-mipi", "branch"),
            "Layer commit": ("meta-vc-mipi", "release commit"),
            "vc_mipi_nxp": ("vc_mipi_nxp", "SRCREV_vc_mipi_nxp"),
            "vc_mipi_core": ("vc_mipi_core", "SRCREV_vc_mipi_core"),
            "Manifest test pin": ("meta-vc-mipi-test", "manifest revision"),
            "meta-vc-mipi-test": ("meta-vc-mipi-test", "branch"),
            "v4l2-test": ("v4l2-test", "recipe SRCREV"),
        }
        label, source = labels.get(project, (project, ""))
        return next(line for line in section.splitlines()
                    if line.strip().startswith(label) and line.rstrip().endswith(source))

    def test_show_current_reports_unpublished_manifest_and_auxiliary_pins(self):
        aux = self.root / "v4l2-test"
        init_repo(aux)
        git(aux, "commit", "--allow-empty", "-qm", "test source")
        aux_hash = git(aux, "rev-parse", "HEAD")
        git(self.layer, "switch", "-qc", "test")
        (self.layer / "test.bb").write_text(f'SRCREV = "{aux_hash}"\n')
        git(self.layer, "add", "test.bb")
        git(self.layer, "commit", "-qm", "test layer")
        test_hash = git(self.layer, "rev-parse", "HEAD")
        git(self.layer, "switch", "-q", "first")
        for branch in BRANCHES:
            git(self.manifest, "switch", "-q", branch)
            xml = self.manifest / "default.xml"
            xml.write_text(xml.read_text().replace('revision="test"', f'revision="{test_hash}"'))
            git(self.manifest, "commit", "-qam", "pin test layer")
        config = json.loads(self.config.read_text())
        config["test_layer"] = {"branch": "test", "recipe": "test.bb",
                                "source_url": str(aux), "source_branch": "main"}
        self.config.write_text(json.dumps(config))

        for repo in (self.layer, self.manifest):
            self.publish_fixture(repo)
        old = {repo: {branch: git(repo, "rev-parse", branch) for branch in BRANCHES}
               for repo in (self.layer, self.manifest)}
        self.run_release(["create", "DEV-123", "v1.2.3"], "\n\n\n\nyes\n")
        manifest_remote = self.root / "manifest-remote.git"
        for branch in BRANCHES:
            git(manifest_remote, "update-ref", f"refs/heads/{branch}", old[self.manifest][branch])
        before = git(self.manifest, "rev-parse", "first")
        (self.manifest / "untracked").touch()
        result = self.run_release(["show"])
        self.assertIn("In sync", self.report_row(result, "first", "meta-vc-mipi"))
        self.assertIn("Different (+1/-0)", self.report_row(result, "first", "manifest-vc-bsp"))
        layer_pin = self.report_row(result, "first", "Manifest layer pin")
        self.assertRegex(layer_pin, r"meta-vc-mipi\s+[0-9a-f]{7}\s+main\s+OK / Not pinned; Different\s+manifest revision")
        test_pin = self.report_row(result, "first", "v4l2-test")
        self.assertRegex(test_pin, rf"v4l2-test\s+{aux_hash[:7]}\s+{aux_hash[:7]}\s+OK / OK; Same\s+recipe SRCREV")
        self.assertIn("OK / OK; Same", test_pin)
        branch_section = result.stdout.split("Branch: first\n", 1)[1].split(
            "\nBranch:", 1
        )[0]
        ordered_rows = [
            ("manifest-vc-bsp", "branch"),
            ("meta-vc-mipi", "manifest revision"),
            ("meta-vc-mipi", "branch"),
            ("vc_mipi_nxp", "SRCREV_vc_mipi_nxp"),
            ("vc_mipi_core", "SRCREV_vc_mipi_core"),
            ("meta-vc-mipi-test", "manifest revision"),
            ("meta-vc-mipi-test", "branch"),
            ("v4l2-test", "recipe SRCREV"),
        ]
        lines = branch_section.splitlines()
        line_positions = [
            next(index for index, line in enumerate(lines)
                 if line.strip().startswith(project) and line.rstrip().endswith(source))
            for project, source in ordered_rows
        ]
        self.assertEqual(line_positions, sorted(line_positions))
        self.assertIn("    meta-vc-mipi", branch_section)
        self.assertIn("      vc_mipi_nxp", branch_section)
        self.assertIn("      vc_mipi_core", branch_section)
        self.assertNotIn("release commit", branch_section)
        self.assertEqual(git(self.manifest, "rev-parse", "first"), before)
        self.assertEqual(git(self.manifest, "status", "--short"), "?? untracked")

    def test_show_historical_recognizes_legacy_release_and_missing_manifest(self):
        git(self.layer, "commit", "--allow-empty", "-qm",
            "DEV-102 Change SRCREV in kernel-module-isp-vvcam to commit hashes from release v0.5.0")
        historical = git(self.layer, "rev-parse", "first")
        git(self.layer, "commit", "--allow-empty", "-qm", "DEV-123 Update commit hashes for v0.6.0")
        latest = git(self.layer, "rev-parse", "first")
        for repo in (self.layer, self.manifest):
            self.publish_fixture(repo)
        result = self.run_release(["show", "v0.5.0"])
        self.assertRegex(self.report_row(result, "first", "meta-vc-mipi"),
                         rf"meta-vc-mipi\s+{latest[:7]}\s+{latest[:7]}\s+In sync\s+branch")
        self.assertRegex(self.report_row(result, "first", "Layer commit"),
                         rf"meta-vc-mipi\s+{historical[:7]}\s+{historical[:7]}\s+Found / Found; Same\s+release commit")
        self.assertIn("Not found / Not found", self.report_row(result, "first", "Manifest commit"))
        filtered = self.run_release(["show", "v0.5.0", "fir.*"])
        self.assertIn("Branch: first (v0.5.0)", filtered.stdout)
        self.assertNotIn("Branch: second", filtered.stdout)
        filtered = self.run_release([
            "show", "--version", "v0.5.0", "--branch-regex", "fir.*"
        ])
        self.assertIn("Branch: first (v0.5.0)", filtered.stdout)
        self.assertNotIn("Branch: second", filtered.stdout)
        filtered = self.run_release(["show", "-b", "fir.*", "-v", "v0.5.0"])
        self.assertIn("Branch: first (v0.5.0)", filtered.stdout)
        self.assertNotIn("Branch: second", filtered.stdout)
        result = self.run_release(["show", "v9.9.9"], success=False)
        self.assertIn("No release commits found for v9.9.9", result.stderr)

    def test_show_filters_branches_by_regex(self):
        for repo in (self.layer, self.manifest):
            self.publish_fixture(repo)
        result = self.run_release(["show", "sec.*"])
        self.assertIn("Branch: second", result.stdout)
        self.assertNotIn("Branch: first", result.stdout)
        result = self.run_release(["show", "["], success=False)
        self.assertIn("Invalid branch regex", result.stderr)
        result = self.run_release(["show", "missing.*"], success=False)
        self.assertIn("No configured branches match regex", result.stderr)

    def test_sync_pushes_local_commits_and_fast_forwards_remote_commits(self):
        layer_remote = self.publish_fixture(self.layer)
        manifest_remote = self.publish_fixture(self.manifest)

        (self.manifest / "default.xml").write_text("local update\n")
        git(self.manifest, "commit", "-qam", "local manifest update")
        local_manifest = git(self.manifest, "rev-parse", "first")

        remote_worktree = self.clone_remote(layer_remote, "layer-remote-worktree")
        git(remote_worktree, "switch", "-q", "second")
        (remote_worktree / "recipe.bbappend").write_text("remote update\n")
        git(remote_worktree, "commit", "-qam", "remote layer update")
        git(remote_worktree, "push", "-q", "origin", "second")
        remote_layer = git(remote_worktree, "rev-parse", "second")

        result = self.run_release(["sync"], "yes\n")
        self.assertIn("push local commits", result.stdout)
        self.assertIn("fast-forward local branch", result.stdout)
        for repo, remote in ((self.layer, layer_remote), (self.manifest, manifest_remote)):
            for branch in BRANCHES:
                self.assertEqual(
                    git(repo, "rev-parse", f"refs/heads/{branch}"),
                    git(repo, "rev-parse", f"refs/remotes/origin/{branch}"),
                )
        self.assertEqual(git(self.manifest, "rev-parse", "first"), local_manifest)
        self.assertEqual(git(self.layer, "rev-parse", "second"), remote_layer)
        self.assertEqual(git(self.layer, "status", "--porcelain"), "")
        self.assertEqual(git(self.manifest, "status", "--porcelain"), "")

    def test_sync_stops_before_changes_when_any_branch_diverged(self):
        layer_remote = self.publish_fixture(self.layer)
        manifest_remote = self.publish_fixture(self.manifest)

        (self.layer / "recipe.bbappend").write_text("local-only layer change\n")
        git(self.layer, "commit", "-qam", "local layer change")
        layer_local_before = git(self.layer, "rev-parse", "first")
        layer_remote_before = git(layer_remote, "rev-parse", "refs/heads/first")

        (self.manifest / "local-only").write_text("local\n")
        git(self.manifest, "add", "local-only")
        git(self.manifest, "commit", "-qm", "local manifest change")
        local_before = git(self.manifest, "rev-parse", "first")

        remote_worktree = self.clone_remote(manifest_remote, "diverged-remote-worktree")
        git(remote_worktree, "switch", "-q", "first")
        (remote_worktree / "remote-only").write_text("remote\n")
        git(remote_worktree, "add", "remote-only")
        git(remote_worktree, "commit", "-qm", "remote manifest change")
        git(remote_worktree, "push", "-q", "origin", "first")
        remote_before = git(remote_worktree, "rev-parse", "first")

        result = self.run_release(["sync"], success=False)
        self.assertIn("has diverged", result.stderr)
        self.assertEqual(git(self.manifest, "rev-parse", "first"), local_before)
        self.assertEqual(git(manifest_remote, "rev-parse", "refs/heads/first"), remote_before)
        self.assertEqual(git(self.layer, "rev-parse", "first"), layer_local_before)
        self.assertEqual(git(layer_remote, "rev-parse", "refs/heads/first"), layer_remote_before)


if __name__ == "__main__":
    unittest.main()
