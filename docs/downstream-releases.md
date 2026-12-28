# Downstream releases and manual Mac installation

[Actions](https://github.com/MrTCardiffUK/omlx/actions/workflows/downstream.yml) · [Downstream source](https://github.com/MrTCardiffUK/omlx/tree/downstream) · [Candidate branches](https://github.com/MrTCardiffUK/omlx/branches/all?query=candidates%2F)

## What gets built

The default branch `main` holds the automation. **Use `downstream` for the accepted patches.** Its starting point is [c12c0a7](https://github.com/MrTCardiffUK/omlx/commit/c12c0a70ece28b178f7b572c7f11ef0a2536eac9). The dashboard experiment and notes branches are independent.

At 06:23 UTC daily, or via **Run workflow** on main, the workflow checks the highest numbered published release in each channel. Plain vX.Y.Z releases are stable unless marked as prereleases. Recognised dev, alpha, beta and rc suffixes always use development. Already incorporated releases are skipped. Untagged main commits are excluded.

1. Merge the upstream tag into the current downstream commit using Git history. Retain the fork's existing workflow files in the resulting tree. See the job summary for overlapping files, possible upstream equivalents and conflicts.
2. On a standard Linux runner, compile the Python package and run portable tracker and SpecPrefill tests, Gemma shape and parser checks, and source checks for downstream features. A source check can flag a harmless refactor. It cannot verify GPU behavior.
3. On a separate runner, reconstruct each passing tree and verify both input SHAs. Publish only to a new `candidates/stable/<tag>-<base>` or `candidates/development/<tag>-<base>` branch. The suffix identifies the downstream base. **Use the full candidate commit in the job summary for installation.** A clean merge still needs human review and Mac validation.

A conflicting or failing channel publishes nothing. Review its job summary and failing step. Reconcile changes on a separate local branch from downstream, check for superseded patches, run the Mac tests, then deliberately update downstream. Existing candidate names are never overwritten. The workflow does not open pull requests, publish releases, connect to Macs or change the accepted branch.

## Enable and monitor

Check the [Actions tab](https://github.com/MrTCardiffUK/omlx/actions) on the fork. Forks can have Actions disabled. Review the inherited workflows before enabling Actions. Allow the downstream workflow to use a standard GitHub-hosted Ubuntu runner, actions/checkout and a job-scoped contents write token. No personal token or Mac credentials are required by the workflow. Check the first run manually and verify the schedule remains enabled after extended repository inactivity. See [GitHub scheduling rules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

## Build a candidate manually on Apple Silicon

Review the diff linked from the summary, especially shared files, dependency pins and build scripts. Use full Xcode with the Metal toolchain and an arm64 Python supported by the release. Run one Mac at a time. Replace the two values below. The clone also works with `branch=downstream` and its matching full commit to rebuild the accepted source.

```bash
branch='candidates/stable/REPLACE-WITH-BRANCH-SUFFIX'
sha='REPLACE-WITH-FULL-CANDIDATE-COMMIT'
release="$HOME/Developer/omlx-releases/$sha"
(
  set -eu
  umask 077
  mkdir -p "$HOME/Developer/omlx-releases"
  mkdir "$release"
  git clone --single-branch --branch "$branch" https://github.com/MrTCardiffUK/omlx.git "$release/source"
  cd "$release/source"
  test "$(git rev-parse HEAD)" = "$sha"
  /opt/homebrew/opt/python@3.11/bin/python3.11 -m venv "$release/venv"
  . "$release/venv/bin/activate"
  python -m pip install --upgrade pip
  make dev PYTHON="$release/venv/bin/python"
  python -m pip check
  mkdir -p "$release/check-home"
  export HOME="$release/check-home" OMLX_BASE_PATH="$release/check-home/.omlx"
  export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
  python -m pytest tests/test_prefill_transient_tracker.py tests/test_prefill_oom_graceful.py \
    tests/test_scheduler_prefill_memory_guard.py tests/test_specprefill_policy.py \
    tests/test_specprefill_draft.py tests/test_oqh_watchdog_safe.py tests/test_grammar.py
  python -m pytest tests/test_oqh.py -k gemma4
  python -m pytest -m '' tests/integration/test_server_endpoints.py -k systemone
  python -m pytest
)
```

This is an editable install. Keep the source tree at the pinned commit. Review all failures before activation. Known limitations include shared-KV numerical comparisons and affine-cache tests in the [previous validation](https://github.com/MrTCardiffUK/omlx/blob/notes/gemma4-26b-oqh-dashboard/docs/experiments/omlx-0810-dev1-gemma-hindsight-20261228.md). Test synthetic traffic on an isolated loopback instance with separate settings and cache. Check Gemma JSON with thinking off, the decision header, concurrent helper residency, long Qwen draft scoring and Inkling DFlash as applicable. Avoid sending production memory data to a candidate.

## Optional service switch

For the headless user LaunchAgent below, use the same terminal and `release` variable. Confirm there are no active or waiting requests. This step interrupts serving. Verify the existing launch definition uses this label and executable argument. Other installations require their own service manager.

```bash
agent="$HOME/Library/LaunchAgents/sh.brew.omlx.plist"
domain="user/$(id -u)"
(
  set -eu
  umask 077
  test -x "$release/venv/bin/omlx"
  test "$(git -C "$release/source" rev-parse HEAD)" = "$sha"
  test "$(plutil -extract Label raw "$agent")" = sh.brew.omlx
  test ! -e "$release/previous.plist"
  cp -p "$agent" "$release/previous.plist"
  plutil -replace ProgramArguments.0 -string "$release/venv/bin/omlx" -o "$release/next.plist" "$agent"
  plutil -lint "$release/next.plist"
  launchctl bootout "$domain/sh.brew.omlx"
  cp "$release/next.plist" "$agent"
  launchctl bootstrap "$domain" "$agent"
)
```

Once startup completes, verify `curl -fsS http://127.0.0.1:8000/health`, the admin page, launch path, model list, all five kernels and the intended profile settings. Compare the actual commit since different builds can share a version string. If the new service fails, restore the previous definition before touching another Mac.

```bash
(
  set -eu
  plutil -lint "$release/previous.plist"
  if launchctl print "$domain/sh.brew.omlx" >/dev/null 2>&1; then
    launchctl bootout "$domain/sh.brew.omlx"
  fi
  cp "$release/previous.plist" "$agent"
  launchctl bootstrap "$domain" "$agent"
)
```

## Promote only after review

If the candidate should become the next accepted base, use an authenticated checkout of this fork. Confirm `origin` points to MrTCardiffUK/omlx. Fetch the candidate, verify its SHA and ancestry, then use a normal fast-forward push. A diverged branch requires a fresh integration.

```bash
(
  set -eu
  git fetch origin refs/heads/downstream
  base=$(git rev-parse FETCH_HEAD)
  git fetch origin "refs/heads/$branch"
  test "$(git rev-parse FETCH_HEAD)" = "$sha"
  git merge-base --is-ancestor "$base" "$sha"
  git push origin "$sha:refs/heads/downstream"
)
```
