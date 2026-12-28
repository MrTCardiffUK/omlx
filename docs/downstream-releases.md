# Downstream releases and manual Mac installation

[Actions](https://github.com/MrTCardiffUK/omlx/actions/workflows/downstream.yml) · [Downstream source](https://github.com/MrTCardiffUK/omlx/tree/downstream) · [Candidate branches](https://github.com/MrTCardiffUK/omlx/branches/all?query=candidates%2F)

## What gets built

The default branch `main` holds the automation. **Use `downstream` for the accepted patches.** Its starting point is [c12c0a7](https://github.com/MrTCardiffUK/omlx/commit/c12c0a70ece28b178f7b572c7f11ef0a2536eac9). The dashboard experiment and notes branches are independent.

At 06:23 UTC daily, or via **Run workflow** on main, the workflow checks the highest numbered published release in each channel. Plain vX.Y.Z releases are stable unless marked as prereleases. Recognised dev, alpha, beta and rc suffixes always use development. Already incorporated releases are skipped. Untagged main commits are excluded.

1. Merge the upstream tag into the current downstream commit using Git history. Retain the fork's existing workflow files in the resulting tree. See the job summary for overlapping files, possible upstream equivalents and conflicts.
2. On a standard Linux runner, compile the Python package and run portable tracker and SpecPrefill tests, Gemma shape and parser checks, and source checks for downstream features. A source check can flag a harmless refactor. It cannot verify GPU behavior.
3. Reconstruct the passing tree on a separate runner and verify the input commits. Publish it under `candidates/stable/<tag>-<base>` or `candidates/development/<tag>-<base>`. The suffix identifies the downstream base. Existing candidates are never overwritten.
4. Run [macOS CI](../.github/workflows/ci.yml) on the exact published commit with read-only permissions. Checks cover Python 3.11 through 3.13, Hindsight decision responses, web scripts, the API-only server, native kernels, Gemma, watchdog recovery and the Swift app.
5. **Both stable and development releases can advance `downstream` automatically.** Only the highest published version across both channels is eligible, and its portable and macOS checks must pass. A final release outranks its own prereleases, and a newer development series outranks an older stable release. The merged source version must match the tag and exceed the accepted version. Recheck the workflow revision, latest release, base, merge tree, parents and tested SHA. One atomic push saves the previous commit as `rollback/<full-previous-sha>` and advances `downstream`. A concurrent change to the base blocks the push. If the newest candidate fails, an older passing candidate cannot take its place.

## Failures and retries

The daily scan skips existing candidates. There is no separate daily macOS build of `main`. If GitHub fails to assign a Mac, the workflow can dispatch one more run for the same candidate. Every unsuccessful job for that candidate must have no runner, no executed steps and a runner allocation failure annotation. A queue delay notice alone is insufficient. The retry checks the inputs and reruns validation. The original run can still send a failure email.

A conflict, failed test or exhausted retry leaves that channel unpromoted. Inspect the failed step and job summary. To recheck an existing candidate for the current release, choose **Run workflow** on `main` and leave the retry fields blank. This can promote the newest passing stable or development release. For a source conflict, reconcile overlapping changes separately and review any superseded patch before updating the base.

The fork uses standard GitHub-hosted runners. Only the publish and promote jobs can write repository contents. The capacity check reads job annotations and has Actions write access to dispatch a retry. These jobs use the workflow code on `main`. They do not execute candidate code. No personal token or Mac credentials are needed. Check the [schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) after extended repository inactivity.

## Install manually on Apple Silicon

Branch promotion never installs software or restarts a service. Review the linked diff, especially shared files, dependency pins and build scripts. Use full Xcode with the Metal toolchain and an arm64 Python supported by the release. Run one Mac at a time. Set `sha` to the full commit from the promotion summary. To rebuild an older version, set `branch` to its `rollback/<full-previous-sha>` ref and `sha` to that same previous commit.

```bash
branch=downstream
sha='REPLACE-WITH-FULL-ACCEPTED-COMMIT'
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
