"""Prepare and publish release candidates in the downstream fork."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

UPSTREAM = "jundot/omlx"
FORK = "MrTCardiffUK/omlx"
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:[.-]?(dev|a|b|alpha|beta|rc)[.-]?(\d+))?")
CHANNELS = ("stable", "development")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def report(line):
    print(line, flush=True)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print(line + "\n", file=summary)


def version_key(match):
    rank = {"dev": 0, "a": 1, "alpha": 1, "b": 2, "beta": 2, "rc": 3, None: 4}
    return (*map(int, match.groups()[:3]), rank[match[4]], int(match[5] or 0))


def source_version(commit):
    source = git("show", f"{commit}:omlx/_version.py")
    match = re.search(r"""^__version__\s*=\s*["']([^"']+)["']""", source, re.MULTILINE)
    if not match or not (version := TAG.fullmatch("v" + match[1])):
        raise ValueError("Unrecognised oMLX source version")
    return version_key(version)


def select(releases, channel):
    versions = {}
    for release in releases:
        tag = release["tag_name"]
        match = TAG.fullmatch(tag)
        if release["draft"] or not match:
            continue
        development = release["prerelease"] or bool(match[4])
        if channel and development != (channel == "development"):
            continue
        versions[version_key(match)] = tag
    return versions[max(versions)] if versions else None


def latest(channel):
    headers = {"Accept": "application/vnd.github+json"}
    if "GH_TOKEN" in os.environ:
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    releases = []
    page = 1
    while True:
        url = f"https://api.github.com/repos/{UPSTREAM}/releases?per_page=100&page={page}"
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            batch = json.load(response)
        releases.extend(batch)
        if len(batch) < 100:
            return select(releases, channel)
        page += 1


def resolve(tag):
    if not TAG.fullmatch(tag):
        raise ValueError("Invalid release tag")
    git("fetch", "--no-tags", "origin", "refs/heads/downstream")
    base = git("rev-parse", "FETCH_HEAD^{commit}")
    git("fetch", "--no-tags", f"https://github.com/{UPSTREAM}.git", f"refs/tags/{tag}")
    return base, git("rev-parse", "FETCH_HEAD^{commit}")


def candidate_patch(base, release):
    return Path(__file__).with_name(f"{base[:12]}-{release[:12]}.patch")


def branch(channel, tag, base, release):
    name = f"candidates/{channel}/{tag}-{base[:12]}"
    patch = candidate_patch(base, release)
    if patch.is_file():
        name += "-" + git("hash-object", str(patch))[:12]
    return name


def merge(base, release):
    common = git("merge-base", base, release)
    if common == release:
        report("This release is already included in downstream.")
        return None
    changed = set(git("diff", "--name-only", common, base).splitlines())
    incoming = set(git("diff", "--name-only", common, release).splitlines())
    overlap = sorted(changed & incoming)
    report(f"Merge base `{common}`. Downstream files {len(changed)}, upstream files {len(incoming)}.")
    if overlap:
        report("Review overlapping changes in " + ", ".join(f"`{f}`" for f in overlap))
    result = subprocess.run(
        ["git", "merge-tree", "--write-tree", "--name-only", "--no-messages", base, release],
        text=True, stdout=subprocess.PIPE,
    )
    if result.returncode == 1:
        report("**Merge conflict.** No candidate will be published.\n\n```\n" +
               "\n".join(result.stdout.splitlines()[1:]) + "\n```")
    result.check_returncode()
    tree = result.stdout.strip()
    # Runner tokens cannot import workflow changes from another repository.
    patch = candidate_patch(base, release)
    workflows = any(f.startswith(".github/workflows/") for f in incoming)
    if workflows or patch.is_file():
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
            subprocess.run(["git", "read-tree", tree], check=True, env=env)
            if patch.is_file():
                subprocess.run(["git", "apply", "--cached", str(patch)], check=True, env=env)
                report(f"Applied candidate correction `{patch.name}`.")
            subprocess.run(
                ["git", "restore", "--staged", "--source", base, "--", ".github/workflows"],
                check=True, env=env,
            )
            tree = subprocess.check_output(["git", "write-tree"], text=True, env=env).strip()
        if workflows:
            report("Retained the downstream workflow files. Review upstream CI changes separately.")
    remaining = set(git("diff", "--name-only", release, tree).splitlines())
    absorbed = sorted(changed - remaining)
    if absorbed:
        report("Possible upstream equivalents, now identical in " +
               ", ".join(f"`{f}`" for f in absorbed))
    report(f"Candidate tree `{tree}`.")
    return tree


def prepare(channel):
    retries = {lane: os.environ.get(f"RETRY_{lane.upper()}", "") for lane in CHANNELS}
    retry = retries[channel]
    if any(retries.values()) and not retry:
        return
    tag = latest(channel)
    report(f"## {channel.capitalize()} release")
    if not tag:
        report("No matching release.")
        return
    base, release = resolve(tag)
    name = branch(channel, tag, base, release)
    report(f"[{tag}](https://github.com/{UPSTREAM}/releases/tag/{tag}) at `{release}` against `{base}`.")
    if version_key(TAG.fullmatch(tag)) < source_version(base):
        report("Skipping an older release than the accepted source.")
        return
    existing = git("ls-remote", "origin", f"refs/heads/{name}")
    if retry and (not existing or existing.split()[0] != retry):
        raise ValueError("Runner retry no longer targets the original candidate")
    if existing:
        git("fetch", "--no-tags", "origin", f"refs/heads/{name}")
        if git("show", "-s", "--format=%P", "FETCH_HEAD") != f"{base} {release}":
            raise ValueError("Existing candidate has different parents. Check for a moved tag.")
        report(f"[Existing candidate](https://github.com/{FORK}/tree/{name}) remains unchanged.")
        if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
            return
    tree = merge(base, release)
    if tree is None:
        return
    if existing and git("rev-parse", "FETCH_HEAD^{tree}") != tree:
        raise ValueError("Existing candidate tree differs from the merge")
    candidate = Path(os.environ["RUNNER_TEMP"]) / "candidate"
    git("worktree", "add", "--quiet", "--detach", str(candidate), base)
    git("-C", str(candidate), "read-tree", "--reset", "-u", tree)
    if git("-C", str(candidate), "write-tree") != tree:
        raise ValueError("Checkout differs from candidate tree")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"receipt={tag} {base} {release} {tree}", file=output)


def checked_merge(channel, receipt):
    tag, base, release, expected = receipt.split()
    if tag != latest(channel) or (base, release) != resolve(tag):
        raise ValueError("Downstream branch or release tag moved during the checks")
    tree = merge(base, release)
    if tree != expected:
        raise ValueError("Rebuilt tree differs from the tested tree")
    return tag, base, release, tree


def verify_candidate(ref, base, release, tree):
    git("fetch", "--no-tags", "origin", ref)
    commit = git("rev-parse", "FETCH_HEAD")
    if git("show", "-s", "--format=%P %T", commit) != f"{base} {release} {tree}":
        raise ValueError("Candidate parents or tree changed")
    return commit


def publish(channel, receipt):
    tag, base, release, tree = checked_merge(channel, receipt)
    name = branch(channel, tag, base, release)
    ref = f"refs/heads/{name}"
    if git("ls-remote", "origin", ref):
        commit = verify_candidate(ref, base, release, tree)
    else:
        note = f"Merge {UPSTREAM} {tag} into downstream for macOS validation"
        commit = git("-c", "user.name=github-actions[bot]",
                     "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                     "commit-tree", tree, "-p", base, "-p", release, "-m", note)
        git("-c", "credential.helper=!gh auth git-credential", "push",
            f"--force-with-lease={ref}:", "origin", f"{commit}:{ref}")
    report(f"**Awaiting macOS CI** [{name}](https://github.com/{FORK}/tree/{name}) at `{commit}`.")
    report(f"[Review changes](https://github.com/{FORK}/compare/{base}...{commit}) before installing.")
    return commit


def promote(channel, receipt, tested):
    if receipt.split()[0] != latest(None):
        report(f"The {channel} candidate is no longer the newest release across both channels.")
        return
    tag, base, release, tree = checked_merge(channel, receipt)
    version = source_version(tree)
    if version != version_key(TAG.fullmatch(tag)) or version <= source_version(base):
        raise ValueError("Candidate source must match its release and advance the accepted version")
    ref = "refs/heads/" + branch(channel, tag, base, release)
    if verify_candidate(ref, base, release, tree) != tested:
        raise ValueError("Candidate changed after macOS validation")
    target = "refs/heads/downstream"
    backup = f"refs/heads/rollback/{base}"
    git("-c", "credential.helper=!gh auth git-credential", "push", "--atomic",
        f"--force-with-lease={target}:{base}", f"--force-with-lease={backup}:",
        "origin", f"{base}:{backup}", f"{tested}:{target}")
    report(f"**Promoted {tag}** to [downstream](https://github.com/{FORK}/commit/{tested}) at `{tested}`.")
    report(f"Previous source preserved at `rollback/{base}`. Installation remains manual.")


if __name__ == "__main__":
    if sys.argv[1] == "prepare" and sys.argv[2] in CHANNELS:
        prepare(sys.argv[2])
    elif sys.argv[1:] == ["publish"]:
        for lane in CHANNELS:
            if os.environ[lane.upper()]:
                sha = publish(lane, os.environ[lane.upper()])
                with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                    print(f"{lane}={sha}", file=output)
    elif sys.argv[1:] == ["promote"]:
        if git("ls-remote", "origin", "refs/heads/main").split()[0] != os.environ["GITHUB_SHA"]:
            raise ValueError("Automation changed during validation")
        for lane in CHANNELS:
            tested = os.environ[f"TESTED_{lane.upper()}"]
            if tested:
                promote(lane, os.environ[lane.upper()], tested)
    else:
        sys.exit("Expected prepare stable, prepare development, publish or promote")
