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


def select(releases, channel):
    versions = {}
    for release in releases:
        tag = release["tag_name"]
        match = TAG.fullmatch(tag)
        if release["draft"] or not match:
            continue
        suffix = match[4]
        development = release["prerelease"] or bool(suffix)
        if development != (channel == "development"):
            continue
        rank = {"dev": 0, "a": 1, "alpha": 1, "b": 2, "beta": 2, "rc": 3, None: 4}
        key = (*map(int, match.groups()[:3]), rank[suffix], int(match[5] or 0))
        versions[key] = tag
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


def branch(channel, tag, base):
    return f"candidates/{channel}/{tag}-{base[:12]}"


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
    if any(f.startswith(".github/workflows/") for f in incoming):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
            for args in (["read-tree", tree], ["restore", "--staged", "--source", base, "--", ".github/workflows"]):
                subprocess.run(["git", *args], check=True, env=env)
            tree = subprocess.check_output(["git", "write-tree"], text=True, env=env).strip()
        report("Retained the downstream workflow files. Review upstream CI changes separately.")
    remaining = set(git("diff", "--name-only", release, tree).splitlines())
    absorbed = sorted(changed - remaining)
    if absorbed:
        report("Possible upstream equivalents, now identical in " +
               ", ".join(f"`{f}`" for f in absorbed))
    report(f"Candidate tree `{tree}`.")
    return tree


def prepare(channel):
    tag = latest(channel)
    report(f"## {channel.capitalize()} release")
    if not tag:
        report("No matching release.")
        return
    base, release = resolve(tag)
    name = branch(channel, tag, base)
    report(f"[{tag}](https://github.com/{UPSTREAM}/releases/tag/{tag}) at `{release}` against `{base}`.")
    existing = git("ls-remote", "origin", f"refs/heads/{name}")
    if existing:
        git("fetch", "--no-tags", "origin", f"refs/heads/{name}")
        if git("show", "-s", "--format=%P", "FETCH_HEAD") != f"{base} {release}":
            raise ValueError("Existing candidate has different parents. Check for a moved tag.")
        report(f"[Existing candidate](https://github.com/{FORK}/tree/{name}) remains unchanged.")
        return
    tree = merge(base, release)
    if tree is None:
        return
    candidate = Path(os.environ["RUNNER_TEMP"]) / "candidate"
    git("worktree", "add", "--quiet", "--detach", str(candidate), base)
    git("-C", str(candidate), "read-tree", "--reset", "-u", tree)
    if git("-C", str(candidate), "write-tree") != tree:
        raise ValueError("Checkout differs from candidate tree")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"receipt={tag} {base} {release} {tree}", file=output)

def publish(channel, receipt):
    tag, base, release, expected = receipt.split()
    if (base, release) != resolve(tag):
        raise ValueError("Downstream branch or release tag moved during the checks")
    tree = merge(base, release)
    if tree != expected:
        raise ValueError("Rebuilt tree differs from the tested tree")
    name = branch(channel, tag, base)
    note = f"Merge {UPSTREAM} {tag} into downstream for manual Mac validation"
    commit = git("-c", "user.name=github-actions[bot]",
                 "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                 "commit-tree", tree, "-p", base, "-p", release, "-m", note)
    ref = f"refs/heads/{name}"
    git("-c", "credential.helper=!gh auth git-credential", "push",
        f"--force-with-lease={ref}:", "origin", f"{commit}:{ref}")
    report(f"**Ready for Mac validation** [{name}](https://github.com/{FORK}/tree/{name}) at `{commit}`.")
    report(f"[Review changes](https://github.com/{FORK}/compare/{base}...{commit}) before installing.")


if __name__ == "__main__":
    if sys.argv[1] == "prepare" and sys.argv[2] in CHANNELS:
        prepare(sys.argv[2])
    elif sys.argv[1:] == ["publish"]:
        for lane in CHANNELS:
            if os.environ[lane.upper()]:
                publish(lane, os.environ[lane.upper()])
    else:
        sys.exit("Expected prepare stable, prepare development or publish")
