#!/usr/bin/env python3
"""Manage and inspect release commits across the BSP repositories."""

from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


VERSION = r"v[0-9]+\.[0-9]+\.[0-9]+"
RELEASE_SUBJECT = re.compile(
    r"DEV-[0-9]+ (?:Update commit hashes for|Change SRCREV .+ to commit hashes from release) "
    rf"({VERSION})"
)
SOURCES = ("vc_mipi_nxp", "vc_mipi_core")
FULL_HASH = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
ROW_PRESENTATION = {
    "manifest-vc-bsp": (0, "manifest-vc-bsp", "branch"),
    "Manifest commit": (1, "  Manifest commit", "release commit"),
    "Manifest layer pin": (2, "  meta-vc-mipi", "manifest revision"),
    "meta-vc-mipi": (3, "    meta-vc-mipi", "branch"),
    "Layer commit": (4, "    meta-vc-mipi", "release commit"),
    "vc_mipi_nxp": (5, "      vc_mipi_nxp", "SRCREV_vc_mipi_nxp"),
    "vc_mipi_core": (6, "      vc_mipi_core", "SRCREV_vc_mipi_core"),
    "Manifest test pin": (7, "  meta-vc-mipi-test", "manifest revision"),
    "meta-vc-mipi-test": (8, "    meta-vc-mipi-test", "branch"),
    "v4l2-test": (9, "      v4l2-test", "recipe SRCREV"),
}


class ReleaseError(Exception):
    pass


def git(repo, *args, input_text=None, env=None, raw=False):
    result = subprocess.run(
        ["git", "--no-pager", "-C", str(repo), *args],
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    if result.returncode:
        raise ReleaseError(
            f"Git failed in {repo}: git {' '.join(args)}\n{result.stderr.strip()}"
        )
    return result.stdout if raw else result.stdout.strip()


def resolve_repo(base, path):
    repo = (base / path).resolve()
    root = Path(git(repo, "rev-parse", "--show-toplevel")).resolve()
    if repo != root:
        raise ReleaseError(f"Repository path is not a Git root: {repo}")
    return repo


def branch_head(repo, branch):
    return git(repo, "rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}")


def release_parent(repo, branch, version):
    head = branch_head(repo, branch)
    subject = git(repo, "show", "-s", "--format=%s", head)
    pattern = rf"DEV-[0-9]+ Update commit hashes for {re.escape(version)}"
    if not re.fullmatch(pattern, subject):
        raise ReleaseError(
            f"{repo} [{branch}]: HEAD is not the release commit for {version}: {subject}"
        )
    parents = git(repo, "rev-list", "--parents", "-n", "1", head).split()
    if len(parents) != 2:
        raise ReleaseError(f"{repo} [{branch}]: release commit must have exactly one parent")
    return head, parents[1]


def check_target(repo, branches):
    if git(repo, "status", "--porcelain", "--untracked-files=all"):
        raise ReleaseError(f"Target repository has uncommitted or untracked changes: {repo}")
    current = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
    worktrees = git(repo, "worktree", "list", "--porcelain").split("\n\n")
    for worktree in worktrees:
        lines = worktree.splitlines()
        if not lines:
            continue
        location = lines[0].removeprefix("worktree ")
        for line in lines:
            if line.startswith("branch refs/heads/"):
                name = line.removeprefix("branch refs/heads/")
                if name in branches and Path(location).resolve() != repo:
                    raise ReleaseError(f"{repo} [{name}] is checked out in another worktree: {location}")
    return current


def read_file(repo, revision, path):
    if not path or path.startswith("/") or ".." in Path(path).parts:
        raise ReleaseError(f"Invalid repository file path: {path}")
    return git(repo, "show", f"{revision}:{path}", raw=True)


def release_tag(branch, version):
    return f"{branch}-{version[1:]}"


def check_documentation(repo, revision, entry, version):
    path = entry["documentation"]
    content = read_file(repo, revision, path)
    expected = f"refs/tags/{release_tag(entry['name'], version)}"
    matches = []
    for line in content.splitlines():
        if "repo init" not in line or "manifest-vc-bsp" not in line:
            continue
        try:
            words = shlex.split(line)
        except ValueError as exc:
            raise ReleaseError(f"{path}: invalid shell syntax: {exc}") from exc
        if words and words[0] == "$":
            words = words[1:]
        if words[:2] != ["repo", "init"] or "manifest-vc-bsp" not in line:
            continue
        if "-b" in words and words.index("-b") + 1 < len(words):
            tag = words[words.index("-b") + 1]
            if tag.startswith(f"refs/tags/{entry['name']}-"):
                matches.append((tag, words))
    if len(matches) != 1 or matches[0][0] != expected:
        raise ReleaseError(
            f"{path} at {revision} must contain exactly one repo init for {expected}; "
            "update, commit and publish the documentation before selecting this commit"
        )
    words = matches[0][1]
    if "-m" not in words or words.index("-m") + 1 >= len(words) or words[words.index("-m") + 1] != entry["manifest"]:
        raise ReleaseError(f"{path} at {revision}: repo init must select manifest {entry['manifest']}")


def recipe_assignment(content, variable):
    matches = list(re.finditer(
        rf'^[ \t]*{re.escape(variable)}[ \t]*=[ \t]*"([^"\n]*)"', content, re.MULTILINE
    ))
    if len(matches) != 1:
        raise ReleaseError(f"Expected exactly one {variable} assignment, found {len(matches)}")
    return matches[0]


def recipe_content(content, selections):
    for name, revision in selections.items():
        start, end = recipe_assignment(content, f"SRCREV_{name}").span(1)
        content = content[:start] + revision + content[end:]
    return content


def check_recipe_branches(content, sources):
    for name, (_, branch, _) in sources.items():
        lines = [
            line for line in content.splitlines()
            if re.search(rf"(?:^|;)name={re.escape(name)}(?:;|\s|\\|$)", line)
        ]
        if len(lines) != 1:
            raise ReleaseError(f"Expected one source URI named {name}, found {len(lines)}")
        match = re.search(r"(?:^|;)branch=([^;\s\\]+)", lines[0])
        if not match or match[1] != branch:
            raise ReleaseError(f"Recipe branch for {name} does not match configured branch {branch}")


def manifest_content(content, project_path, revision=None):
    try:
        ET.fromstring(content)
    except ET.ParseError as exc:
        raise ReleaseError(f"Invalid manifest XML: {exc}") from exc

    pattern = re.compile(r"<project\b[^>]*>", re.DOTALL)
    matches = []
    for match in pattern.finditer(content):
        tag = match.group()
        try:
            element = ET.fromstring(tag if tag.rstrip().endswith("/>") else tag + "</project>")
        except ET.ParseError as exc:
            raise ReleaseError(f"Invalid project element: {exc}") from exc
        if element.get("name") == "meta-vc-mipi" and element.get("path") == project_path:
            matches.append((match, element))
    if len(matches) != 1:
        raise ReleaseError(f"Expected one meta-vc-mipi project at {project_path}, found {len(matches)}")
    match, element = matches[0]
    previous = element.get("revision")
    if previous is None:
        raise ReleaseError(f"Manifest project {project_path} has no revision")
    if revision is None:
        return previous
    tag, count = re.subn(
        r'(\brevision\s*=\s*)(["\'])(.*?)(\2)',
        lambda m: m[1] + m[2] + revision + m[4],
        match.group(),
        count=1,
        flags=re.DOTALL,
    )
    if count != 1:
        raise ReleaseError(f"Cannot replace revision for {project_path}")
    result = content[:match.start()] + tag + content[match.end():]
    ET.fromstring(result)
    return result


def select_revision(name, source, branch):
    repo, source_branch, remote = source
    print(f"\n[{branch}] Select {name} commit from {source_branch}:")
    print(git(repo, "log", "-10", "--format=%h %s", f"refs/heads/{source_branch}"))
    while True:
        choice = input("Commit hash (Enter = latest): ").strip()
        try:
            revision = git(repo, "rev-parse", "--verify", f"{choice or 'refs/heads/' + source_branch}^{{commit}}")
            git(repo, "merge-base", "--is-ancestor", revision, f"refs/heads/{source_branch}")
            git(repo, "merge-base", "--is-ancestor", revision, f"refs/remotes/{remote}/{source_branch}")
        except ReleaseError as exc:
            print(f"Invalid selection or commit not on local and remote-tracking branches: {exc}")
            continue
        print(f"Selected {name}: {revision}")
        return revision


def make_commit(repo, tree_base, parent, filename, content, message):
    with tempfile.TemporaryDirectory(prefix="vc-release-index-") as directory:
        env = os.environ.copy()
        env["GIT_INDEX_FILE"] = str(Path(directory) / "index")
        git(repo, "read-tree", tree_base, env=env)
        blob = git(repo, "hash-object", "-w", "--stdin", input_text=content, env=env)
        entry = git(repo, "ls-tree", tree_base, "--", filename).split()
        if len(entry) < 4 or entry[1] != "blob":
            raise ReleaseError(f"Expected a tracked file in {repo}: {filename}")
        git(repo, "update-index", "--add", "--cacheinfo", entry[0], blob, filename, env=env)
        tree = git(repo, "write-tree", env=env)
        return git(repo, "commit-tree", tree, "-p", parent, input_text=message + "\n", env=env)


def ref_tip(repo, ref):
    for line in git(repo, "for-each-ref", "--format=%(refname) %(objectname)", ref).splitlines():
        name, commit = line.split()
        if name == ref:
            return commit
    return None


def compare_tips(repo, local, remote):
    if not local or not remote:
        return "Missing ref"
    if local == remote:
        return "In sync"
    ahead, behind = git(repo, "rev-list", "--left-right", "--count", f"{local}...{remote}").split()
    return f"{'Diverged' if ahead != '0' and behind != '0' else 'Different'} (+{ahead}/-{behind})"


def release_commit(repo, tip, version):
    if not tip or version is None:
        return tip
    for line in git(repo, "log", "--first-parent", "--format=%H %s", tip).splitlines():
        commit, _, subject = line.partition(" ")
        match = RELEASE_SUBJECT.fullmatch(subject)
        if match and match[1] == version:
            return commit
    return None


@lru_cache(maxsize=256)
def pin_status(repo, pin, tip):
    if not FULL_HASH.fullmatch(pin):
        return "Not pinned"
    if not tip:
        return "Missing branch"
    if git(repo, "cat-file", "--batch-check=%(objecttype)", input_text=pin + "\n") != "commit":
        return "Unknown commit"
    if git(repo, "rev-list", "--max-count=1", pin, "--not", tip):
        return "Not on branch"
    return "OK"


def display_revision(revision):
    if revision is None:
        return "-"
    return revision[:7] if FULL_HASH.fullmatch(revision) else revision


def print_table(title, headers, rows, highlight_title=False):
    if highlight_title and sys.stdout.isatty() and "NO_COLOR" not in os.environ:
        title = f"\033[1;33m{title}\033[0m"
    print(f"\n{title}")
    widths = [max(map(len, column)) for column in zip(headers, *rows)]
    for row in (headers, tuple("-" * width for width in widths), *rows):
        print("  ".join(value.ljust(width) for value, width in zip(row, widths)).rstrip())


def show_release(layer, manifest, branches, sources, config, version):
    layer_remote = config.get("layer_remote", "origin")
    manifest_remote = config.get("manifest_remote", "origin")
    test = config.get("test_layer")
    repo_remotes = {(layer, layer_remote), (manifest, manifest_remote)}
    repo_remotes.update((repo, remote) for repo, _, remote in sources.values())
    failed = set()
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for repo, remote in sorted(repo_remotes):
        print(f"Fetching {repo.name} ({remote})...", flush=True)
        try:
            git(repo, "fetch", "--prune", "--no-tags", "--no-write-fetch-head", "--refmap=",
                "--", remote, f"+refs/heads/*:refs/remotes/{remote}/*", env=env)
        except ReleaseError as exc:
            failed.add((repo, remote))
            print(f"Warning: using cached refs for {repo.name} ({remote}): {exc}", file=sys.stderr)

    tip_rows = []
    shared_tip_rows = []
    pin_rows = []
    missing = (None, "Not found")
    found_release = False

    def tips(project, repo, branch, remote, group=None, record=True):
        local = ref_tip(repo, f"refs/heads/{branch}")
        upstream = ref_tip(repo, f"refs/remotes/{remote}/{branch}")
        status = compare_tips(repo, local, upstream)
        if (repo, remote) in failed:
            status += " (cached)"
        row = (group or branch, project, display_revision(local), display_revision(upstream), status)
        if record:
            (tip_rows if group else shared_tip_rows).append(row)
        return local, upstream

    def pin_row(branch, project, local, remote):
        lp, ls = local
        rp, rs = remote
        comparison = ("Same" if lp == rp else "Different") if lp and rp else "-"
        pin_rows.append((branch, project, display_revision(lp), display_revision(rp),
                         f"{ls} / {rs}; {comparison}"))

    def inspect_file(repo, commit, path, read):
        try:
            return read(read_file(repo, commit, path))
        except ReleaseError as exc:
            print(f"Warning: {repo.name} {commit[:12]}:{path}: {exc}", file=sys.stderr)
            return None

    source_tips = {name: tips(name, *source) for name, source in sources.items()}
    test_tips = tips("meta-vc-mipi-test", layer, test["branch"], layer_remote,
                     record=False) if test else None
    with tempfile.TemporaryDirectory(prefix="vc-release-show-") as directory:
        test_tip = None
        if test:
            print("Fetching v4l2-test for commit verification...", flush=True)
            try:
                git(directory, "init", "--bare", "--quiet")
                git(directory, "fetch", "--no-tags", "--", test["source_url"],
                    f"refs/heads/{test['source_branch']}", env=env)
                test_tip = git(directory, "rev-parse", "FETCH_HEAD")
            except ReleaseError as exc:
                failed.add(("v4l2-test", test["source_url"]))
                print(f"Warning: unable to verify v4l2-test upstream: {exc}", file=sys.stderr)

        for entry in branches:
            branch = entry["name"]
            layers = tips("meta-vc-mipi", layer, branch, layer_remote, branch)
            manifests = tips("manifest-vc-bsp", manifest, branch, manifest_remote, branch)
            if test_tips:
                status = compare_tips(layer, *test_tips)
                if (layer, layer_remote) in failed:
                    status += " (cached)"
                tip_rows.append((branch, "meta-vc-mipi-test",
                                 display_revision(test_tips[0]),
                                 display_revision(test_tips[1]), status))
            sides = []
            for i, (layer_tip, manifest_tip) in enumerate(zip(layers, manifests)):
                lc = release_commit(layer, layer_tip, version)
                mc = release_commit(manifest, manifest_tip, version)
                found_release |= bool(lc or mc)
                side = {"Layer commit": (lc, "Found") if lc else missing,
                        "Manifest commit": (mc, "Found") if mc else missing}
                if lc:
                    recipe = inspect_file(layer, lc, entry["recipe"], lambda text: text)
                    for name, (repo, _, _) in sources.items() if recipe is not None else ():
                        try:
                            pin = recipe_assignment(recipe, f"SRCREV_{name}")[1]
                        except ReleaseError as exc:
                            print(f"Warning: {layer.name} {lc[:12]}:{entry['recipe']}: {exc}", file=sys.stderr)
                            continue
                        side[name] = pin, pin_status(repo, pin, source_tips[name][i])
                if mc:
                    pin = inspect_file(manifest, mc, entry["manifest"],
                                       lambda text: manifest_content(text, entry["project_path"]))
                    if pin is not None:
                        status = pin_status(layer, pin, layer_tip)
                        if status == "OK" and pin != lc:
                            status = "Wrong layer commit"
                        side["Manifest layer pin"] = pin, status
                    if test:
                        test_pin = inspect_file(manifest, mc, entry["manifest"], lambda text:
                                                manifest_content(text, entry["project_path"] + "-test"))
                        if test_pin is not None:
                            status = pin_status(layer, test_pin, test_tips[i])
                            side["Manifest test pin"] = test_pin, status
                            if status == "OK":
                                pin = inspect_file(layer, test_pin, test["recipe"],
                                                   lambda text: recipe_assignment(text, "SRCREV")[1])
                                if pin is not None:
                                    status = (pin_status(directory, pin, test_tip) if test_tip
                                              else "Upstream unavailable")
                                    side["v4l2-test"] = pin, status
                sides.append(side)
            projects = ("Layer commit", "Manifest commit", "Manifest layer pin", *sources)
            if test:
                projects += ("Manifest test pin", "v4l2-test")
            for project, refs in (("Layer commit", layers), ("Manifest commit", manifests)):
                if all(tip and side[project][0] == tip for tip, side in zip(refs, sides)):
                    projects = tuple(name for name in projects if name != project)
            for project in projects:
                pin_row(branch, project, *(side.get(project, missing) for side in sides))

    if shared_tip_rows:
        print_table("Shared source branch status", (
            "Project", "Branch", "Local", "Remote", "Status"
        ), [(project, branch, local, remote, status)
            for branch, project, local, remote, status in shared_tip_rows])
    if test:
        print("\nv4l2-test has no configured local checkout; recipe pins are checked against upstream.")
    if failed:
        print("\nWarning: remote verification is incomplete; cached values may be stale.")
    for entry in branches:
        branch = entry["name"]
        grouped_rows = [(project, local, remote, status)
                        for row_branch, project, local, remote, status in tip_rows + pin_rows
                        if row_branch == branch]
        grouped_rows.sort(key=lambda row: ROW_PRESENTATION.get(row[0], (100, "", ""))[0])
        rows = [(ROW_PRESENTATION.get(project, (100, project, ""))[1],
                 local, remote, status, ROW_PRESENTATION.get(project, (100, project, ""))[2])
                for project, local, remote, status in grouped_rows]
        title = f"Branch: {branch}" + (f" ({version})" if version else "")
        print_table(title, (
            "Repository", "Local", "Remote", "Status", "Hash source"
        ), rows, highlight_title=True)
    if version and not found_release:
        raise ReleaseError(f"No release commits found for {version} on the configured branches")
    if failed:
        raise ReleaseError("Could not verify all live remotes")


def parse_show_arguments(args):
    version = None
    branch_pattern = None
    positional = []
    index = 0
    while index < len(args):
        argument = args[index]
        if argument in ("-v", "--version", "-b", "--branch-regex"):
            index += 1
            if index >= len(args):
                raise ReleaseError(f"Missing value after {argument}")
            value = args[index]
            if argument in ("-v", "--version"):
                if version is not None:
                    raise ReleaseError("Specify the release version only once")
                version = value
            else:
                if branch_pattern is not None:
                    raise ReleaseError("Specify the branch regex only once")
                branch_pattern = value
        elif argument.startswith("-"):
            raise ReleaseError(f"Unknown show option: {argument}")
        else:
            positional.append(argument)
        index += 1

    if len(positional) > 2:
        raise ReleaseError("Usage: release.sh show [-v VERSION] [-b BRANCH_REGEX]")
    for value in positional:
        if re.fullmatch(VERSION, value):
            if version is not None:
                raise ReleaseError("Specify the release version only once")
            version = value
        else:
            if branch_pattern is not None:
                raise ReleaseError("Specify the branch regex only once")
            branch_pattern = value
    return version, branch_pattern


def fetch_remote(repo, remote):
    git(repo, "fetch", "--prune", "--no-tags", "--no-write-fetch-head", "--refmap=",
        "--", remote, f"+refs/heads/*:refs/remotes/{remote}/*")


def check_create_remotes(repositories, branches):
    for repo, remote in repositories:
        print(f"Checking {repo.name} branches against {remote}...", flush=True)
        refspecs = [f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}" for branch in branches]
        git(repo, "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=",
            "--", remote, *refspecs)
        for branch in branches:
            local = branch_head(repo, branch)
            upstream = git(repo, "rev-parse", "--verify",
                           f"refs/remotes/{remote}/{branch}^{{commit}}")
            ahead, behind = git(repo, "rev-list", "--left-right", "--count",
                                f"{local}...{upstream}").split()
            if behind != "0":
                status = "diverged" if ahead != "0" else "behind"
                raise ReleaseError(
                    f"{repo} [{branch}] is {status} relative to {remote} "
                    f"(+{ahead}/-{behind}); synchronize it before creating a release"
                )


def check_publish_state(repositories, manifest, branches, version, action, plans=None):
    check_create_remotes(repositories, branches)
    state = {}
    for repo, remote in repositories:
        refs = [f"refs/heads/{branch}" for branch in branches]
        if repo == manifest:
            refs += [f"refs/tags/{release_tag(branch, version)}" for branch in branches]
        lines = git(repo, "ls-remote", "--refs", remote, *refs).splitlines()
        remote_refs = dict(line.split()[::-1] for line in lines)
        for branch in branches:
            ref = f"refs/heads/{branch}"
            upstream = ref_tip(repo, f"refs/remotes/{remote}/{branch}")
            if remote_refs.get(ref) != upstream:
                raise ReleaseError(f"{repo} [{branch}]: remote changed during preflight; retry")
            state[(repo, ref)] = upstream
            if action != "create" and plans:
                old = next(p[1] if repo != manifest else p[3] for p in plans if p[0]["name"] == branch)
                if (release_commit(repo, upstream, version) is not None or
                        git(repo, "rev-list", "--count", old, f"^{upstream}") == "0"):
                    raise ReleaseError(
                        f"{repo} [{branch}]: release commit is already published; "
                        f"{action} stopped without changes"
                    )
        if repo == manifest:
            for branch in branches:
                ref = f"refs/tags/{release_tag(branch, version)}"
                if ref in remote_refs:
                    raise ReleaseError(f"{repo}: remote tag {ref} already exists; {action} stopped")
                state[(repo, ref)] = None
    return state


def push_release(repo, remote, manifest, updates, version, action, remote_state, dry_run=False):
    refspecs = []
    leases = []
    for branch, _, new_layer, _, new_manifest in updates:
        ref = f"refs/heads/{branch}"
        target = new_manifest if repo == manifest else new_layer
        upstream = remote_state[(repo, ref)]
        if git(repo, "rev-list", "--count", upstream, f"^{target}") != "0":
            raise ReleaseError(f"{repo} [{branch}]: refusing to rewrite a remote branch")
        leases.append(f"--force-with-lease={ref}:{upstream}")
        refspecs.append(f"{target}:{ref}")
        if repo == manifest and action != "delete":
            tag_ref = f"refs/tags/{release_tag(branch, version)}"
            leases.append(f"--force-with-lease={tag_ref}:")
            refspecs.append(f"{new_manifest}:{tag_ref}")
    git(repo, "push", "--atomic", "--porcelain", *(["--dry-run"] if dry_run else []),
        *leases, "--", remote, *refspecs)


def plan_sync(repo, remote, branches):
    plans = []
    for branch in branches:
        local = ref_tip(repo, f"refs/heads/{branch}")
        upstream = ref_tip(repo, f"refs/remotes/{remote}/{branch}")
        if not local and not upstream:
            raise ReleaseError(f"{repo} [{branch}]: neither local nor remote branch exists")
        if not local:
            plans.append((branch, local, upstream, "create-local", "0", "0"))
        elif not upstream:
            plans.append((branch, local, upstream, "publish", "0", "0"))
        elif local == upstream:
            plans.append((branch, local, upstream, "same", "0", "0"))
        else:
            ahead, behind = git(repo, "rev-list", "--left-right", "--count",
                                f"{local}...{upstream}").split()
            if ahead != "0" and behind != "0":
                raise ReleaseError(
                    f"{repo} [{branch}] has diverged (+{ahead}/-{behind}); "
                    "sync stopped without changing branches"
                )
            mode = "push" if behind == "0" else "fast-forward"
            plans.append((branch, local, upstream, mode, ahead, behind))
    return plans


def sync_repositories(layer, manifest, branches, config):
    names = [entry["name"] for entry in branches]
    repositories = (
        (layer, config.get("layer_remote", "origin"), "meta-vc-mipi"),
        (manifest, config.get("manifest_remote", "origin"), "manifest-vc-bsp"),
    )
    current = {
        repo: check_target(repo, names)
        for repo, _, _ in repositories
    }

    plans_by_repo = {}
    for repo, remote, project in repositories:
        print(f"Fetching {project} from {remote}...")
        fetch_remote(repo, remote)
        plans_by_repo[repo] = plan_sync(repo, remote, names)

    changes = []
    for repo, remote, project in repositories:
        for branch, local, upstream, mode, ahead, behind in plans_by_repo[repo]:
            if mode == "same":
                action = "already synchronized"
            elif mode == "push":
                action = f"push local commits (+{ahead})"
            elif mode == "fast-forward":
                action = f"fast-forward local branch (-{behind})"
            elif mode == "create-local":
                action = "create local branch from remote"
            else:
                action = "publish local branch"
            print(f"  {project} [{branch}]: {action}")
            if mode != "same":
                changes.append((repo, remote, project, branch, local, upstream, mode))

    if not changes:
        print("\nAll configured local and remote branches are already synchronized.")
        return
    if input("\nProceed with fast-forwards and pushes? Type yes to confirm: ").strip() != "yes":
        raise ReleaseError("Cancelled; no branches were changed")

    pushed = []
    for repo, remote, project in repositories:
        refspecs = [
            f"refs/heads/{branch}:refs/heads/{branch}"
            for planned_repo, planned_remote, _, branch, _, _, mode in changes
            if planned_repo == repo and planned_remote == remote and mode in ("push", "publish")
        ]
        if not refspecs:
            continue
        print(f"Pushing {project} branches atomically to {remote}...")
        try:
            git(repo, "push", "--atomic", "--porcelain", remote, *refspecs)
            pushed.append(project)
        except ReleaseError:
            if pushed:
                print(
                    "Warning: earlier repository pushes succeeded; no local branches "
                    "have been advanced yet.",
                    file=sys.stderr,
                )
            raise

    final_plans = {}
    try:
        for repo, remote, project in repositories:
            fetch_remote(repo, remote)
            final_plans[repo] = plan_sync(repo, remote, names)
            for branch, _, _, mode, _, _ in final_plans[repo]:
                if mode in ("push", "publish"):
                    raise ReleaseError(
                        f"{project} [{branch}] is still ahead after pushing; "
                        "no local branches have been advanced"
                    )
    except ReleaseError:
        if pushed:
            print(
                "Warning: remote pushes may have succeeded, but local branches "
                "were not advanced. Review the reported remote states.",
                file=sys.stderr,
            )
        raise

    for repo, remote, project in repositories:
        for branch, old, target, mode, _, _ in final_plans[repo]:
            if mode in ("fast-forward", "create-local"):
                current_ref = ref_tip(repo, f"refs/heads/{branch}")
                if current_ref != old:
                    raise ReleaseError(
                        f"{project} [{branch}] changed during sync; "
                        "no local branch update was applied"
                    )

    applied = []
    try:
        for repo, remote, project in repositories:
            for branch, old, target, mode, _, _ in final_plans[repo]:
                if mode not in ("fast-forward", "create-local"):
                    continue
                print(f"Updating local {project} [{branch}] to {target[:7]}")
                if branch == current[repo]:
                    git(repo, "reset", "--keep", target)
                elif old:
                    git(repo, "update-ref", f"refs/heads/{branch}", target, old)
                else:
                    git(repo, "update-ref", f"refs/heads/{branch}", target)
                applied.append((project, branch, target))
    except ReleaseError:
        print("Warning: some local branches may already have been advanced:", file=sys.stderr)
        for project, branch, target in applied:
            print(f"  {project} [{branch}] -> {target}", file=sys.stderr)
        raise
    print("\nAll configured local and remote branches are synchronized.")


def run():
    args = sys.argv[1:]
    branch_pattern = None
    if len(args) == 3 and args[0] in ("create", "update"):
        action, issue, version = args
        if not re.fullmatch(r"DEV-[0-9]+", issue):
            raise ReleaseError("Issue must have the format DEV-123")
        message = f"{issue} Update commit hashes for {version}"
    elif len(args) == 2 and args[0] == "delete":
        action, version = args
        message = None
    elif len(args) == 1 and args[0] == "sync":
        action = args[0]
        version = None
    elif 1 <= len(args) and args[0] == "show":
        action = args[0]
        version, branch_pattern = parse_show_arguments(args[1:])
    else:
        raise ReleaseError("Usage: release.sh create|update DEV-123 v0.6.0\n"
                           "       release.sh delete v0.6.0\n"
                           "       release.sh sync\n"
                           "       release.sh show [-v VERSION] [-b BRANCH_REGEX]")
    if version is not None and not re.fullmatch(VERSION, version):
        raise ReleaseError("Version must have the format v0.6.0")

    config_path = Path(os.environ.get("RELEASE_CONFIG", Path(__file__).with_name("release.json"))).resolve()
    with config_path.open(encoding="utf-8") as file:
        config = json.load(file)
    base = config_path.parent
    layer = resolve_repo(base, config["layer"])
    manifest = resolve_repo(base, config["manifest"])
    if layer == manifest:
        raise ReleaseError("Layer and manifest must be different repositories")
    branches = config["branches"]
    names = [entry["name"] for entry in branches]
    if not names or len(set(names)) != len(names):
        raise ReleaseError("Configuration must contain unique branches")
    if branch_pattern is not None:
        try:
            branch_regex = re.compile(branch_pattern)
        except re.error as exc:
            raise ReleaseError(f"Invalid branch regex {branch_pattern!r}: {exc}") from exc
        branches = [entry for entry in branches if branch_regex.search(entry["name"])]
        if not branches:
            raise ReleaseError(f"No configured branches match regex {branch_pattern!r}")
    sources = {}
    if action not in ("delete", "sync"):
        for name in SOURCES:
            source = config["sources"][name]
            repo = resolve_repo(base, source["path"])
            if action != "show":
                branch_head(repo, source["branch"])
                git(repo, "rev-parse", "--verify", f"refs/remotes/{source['remote']}/{source['branch']}^{{commit}}")
            sources[name] = (repo, source["branch"], source["remote"])

    if action == "show":
        show_release(layer, manifest, branches, sources, config, version)
        return
    if action == "sync":
        sync_repositories(layer, manifest, branches, config)
        return

    print(f"Preflighting {action} {version}; branches and tags will be published after confirmation.")
    current = {repo: check_target(repo, names) for repo in (layer, manifest)}
    target_remotes = ((layer, config.get("layer_remote", "origin")),
                      (manifest, config.get("manifest_remote", "origin")))
    if action != "delete":
        for name, (repo, branch, remote) in sources.items():
            print(f"Fetching {name} [{branch}] from {remote}...", flush=True)
            git(repo, "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=",
                "--", remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")
    plans = []
    for entry in branches:
        branch = entry["name"]
        print(f"Checking {branch}")
        old_layer = branch_head(layer, branch)
        old_manifest = branch_head(manifest, branch)
        if action == "create":
            for repo, head in ((layer, old_layer), (manifest, old_manifest)):
                subjects = git(repo, "log", "--format=%s", head).splitlines()
                if any(re.fullmatch(rf"DEV-[0-9]+ Update commit hashes for {re.escape(version)}", s) for s in subjects):
                    raise ReleaseError(f"{repo} [{branch}]: release {version} already exists")
            layer_parent, manifest_parent = old_layer, old_manifest
        else:
            old_layer, layer_parent = release_parent(layer, branch, version)
            old_manifest, manifest_parent = release_parent(manifest, branch, version)
        recipe = read_file(layer, old_layer, entry["recipe"])
        manifest_text = read_file(manifest, old_manifest, entry["manifest"])
        recipe_content(recipe, {"vc_mipi_nxp": "0" * 40, "vc_mipi_core": "0" * 40})
        if action != "delete":
            check_recipe_branches(recipe, sources)
        previous = manifest_content(manifest_text, entry["project_path"])
        if action != "create" and previous != old_layer:
            raise ReleaseError(f"{manifest} [{branch}]: manifest points to {previous}, not layer release {old_layer}")
        tag_ref = f"refs/tags/{release_tag(branch, version)}"
        tag = ref_tip(manifest, tag_ref)
        if action == "create" and tag is not None:
            raise ReleaseError(f"{manifest}: local tag {tag_ref} already exists")
        if action != "create" and tag != old_manifest:
            raise ReleaseError(f"{manifest}: local tag {tag_ref} must point to release commit {old_manifest}")
        plans.append((entry, old_layer, layer_parent, old_manifest, manifest_parent, recipe, manifest_text))

    remote_state = check_publish_state(target_remotes, manifest, names, version, action, plans)
    updates = []
    chosen_sources = []
    for entry, old_layer, layer_parent, old_manifest, manifest_parent, recipe, manifest_text in plans:
        branch = entry["name"]
        if action == "delete":
            new_layer, new_manifest = layer_parent, manifest_parent
        else:
            selections = {name: select_revision(name, source, branch) for name, source in sources.items()}
            check_documentation(sources["vc_mipi_nxp"][0], selections["vc_mipi_nxp"], entry, version)
            chosen_sources.append((branch, selections))
            new_layer = make_commit(layer, old_layer, layer_parent, entry["recipe"], recipe_content(recipe, selections), message)
            new_manifest = make_commit(manifest, old_manifest, manifest_parent, entry["manifest"], manifest_content(manifest_text, entry["project_path"], new_layer), message)
        updates.append((branch, old_layer, new_layer, old_manifest, new_manifest))

    print("\nProposed local and remote branch and tag changes:")
    for branch, old_layer, new_layer, old_manifest, new_manifest in updates:
        print(f"  {branch}: layer {old_layer} -> {new_layer}")
        print(f"  {branch}: manifest {old_manifest} -> {new_manifest}")
        for repo, _ in target_remotes:
            print(f"    {repo.name} remote: {remote_state[(repo, f'refs/heads/{branch}')]}")
        print(f"  tag {release_tag(branch, version)}: " +
              ("delete locally" if action == "delete" else f"-> {new_manifest}"))
    print("Layer branches will be pushed first, followed by manifest branches and tags.")
    if input("\nApply and publish these changes? Type yes to confirm: ").strip() != "yes":
        raise ReleaseError("Cancelled; no branches were changed")

    # Check every ref and worktree again before applying any changes.
    for repo in (layer, manifest):
        if check_target(repo, names) != current[repo]:
            raise ReleaseError(f"Current branch changed during preparation: {repo}")
    if check_publish_state(target_remotes, manifest, names, version, action, plans) != remote_state:
        raise ReleaseError("Remote refs changed during preparation; no branches were changed")
    for branch, old_layer, _, old_manifest, _ in updates:
        if branch_head(layer, branch) != old_layer or branch_head(manifest, branch) != old_manifest:
            raise ReleaseError(f"Branch {branch} changed during preparation; no branches were changed")
        tag_ref = f"refs/tags/{release_tag(branch, version)}"
        if ref_tip(manifest, tag_ref) != (None if action == "create" else old_manifest):
            raise ReleaseError(f"Tag {tag_ref} changed during preparation; no branches were changed")

    for name, (repo, branch, remote) in sources.items():
        git(repo, "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=",
            "--", remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")
        for release_branch, selections in chosen_sources:
            if git(repo, "rev-list", "--count", selections[name], f"^refs/remotes/{remote}/{branch}") != "0":
                raise ReleaseError(f"{name} selected for {release_branch} is no longer on {remote}/{branch}")
    for repo, remote in target_remotes:
        print(f"Checking push permissions and ref updates for {repo.name}...", flush=True)
        push_release(repo, remote, manifest, updates, version, action, remote_state, dry_run=True)

    for repo in (layer, manifest):
        if check_target(repo, names) != current[repo]:
            raise ReleaseError(f"Current branch changed during push preflight: {repo}")
    for branch, old_layer, _, old_manifest, _ in updates:
        if branch_head(layer, branch) != old_layer or branch_head(manifest, branch) != old_manifest:
            raise ReleaseError(f"Branch {branch} changed during push preflight; no branches were changed")
        tag_ref = f"refs/tags/{release_tag(branch, version)}"
        if ref_tip(manifest, tag_ref) != (None if action == "create" else old_manifest):
            raise ReleaseError(f"Tag {tag_ref} changed during push preflight; no branches were changed")

    applied = []
    try:
        for repo, old_index, new_index in ((layer, 1, 2), (manifest, 3, 4)):
            for update in updates:
                branch, old, new = update[0], update[old_index], update[new_index]
                print(f"Updating {repo} [{branch}]: {old} -> {new}", flush=True)
                if branch == current[repo]:
                    git(repo, "reset", "--keep", new)
                else:
                    git(repo, "update-ref", f"refs/heads/{branch}", new, old)
                applied.append((repo, branch, old, new))
        for branch, _, _, old_manifest, new_manifest in updates:
            tag_ref = f"refs/tags/{release_tag(branch, version)}"
            print(f"{'Deleting' if action == 'delete' else 'Updating'} {manifest} [{tag_ref}]", flush=True)
            if action == "delete":
                git(manifest, "update-ref", "-d", tag_ref, old_manifest)
            elif action == "create":
                git(manifest, "update-ref", tag_ref, new_manifest, "")
            else:
                git(manifest, "update-ref", tag_ref, new_manifest, old_manifest)
    except ReleaseError:
        print("\nSome local branches or tags may already have changed. Recovery information:", file=sys.stderr)
        for repo, branch, old, new in applied:
            print(f"  {repo} [{branch}]: previous {old}, new {new}", file=sys.stderr)
        raise
    pushed = []
    try:
        for repo, remote in target_remotes:
            print(f"Pushing {repo.name} branches{' and tags' if repo == manifest and action != 'delete' else ''} atomically to {remote}...", flush=True)
            push_release(repo, remote, manifest, updates, version, action, remote_state)
            pushed.append(repo.name)
        for repo, remote in target_remotes:
            expected = {}
            for branch, _, new_layer, _, new_manifest in updates:
                expected[f"refs/heads/{branch}"] = new_manifest if repo == manifest else new_layer
                if repo == manifest:
                    expected[f"refs/tags/{release_tag(branch, version)}"] = (
                        None if action == "delete" else new_manifest
                    )
            actual = dict(line.split()[::-1] for line in
                          git(repo, "ls-remote", "--refs", remote, *expected).splitlines())
            for ref, target in expected.items():
                if actual.get(ref) != target:
                    raise ReleaseError(f"{repo}: remote {ref} differs from the published result")
    except ReleaseError:
        print(f"Warning: local branches/tags were changed; successful remote pushes: {', '.join(pushed) or 'none'}. "
              "Check both repositories and all tags before recovery.", file=sys.stderr)
        raise
    print("\nDone. Release branches" +
          (" and tags have" if action != "delete" else " have") + " been published.")


if __name__ == "__main__":
    try:
        run()
    except (ReleaseError, OSError, ValueError, KeyError, EOFError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
