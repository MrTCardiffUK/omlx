import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import release
import runner_retry
from release import git


class ReleaseTests(unittest.TestCase):
    def test_release_channels(self):
        releases = [
            {"tag_name": tag, "prerelease": False, "draft": False}
            for tag in ("v0.8.9", "v0.8.10", "v0.8.11.dev2", "v0.8.11.dev10")
        ]
        releases.append({"tag_name": "v0.9.0", "prerelease": False, "draft": True})
        self.assertEqual(release.select(releases, "stable"), "v0.8.10")
        self.assertEqual(release.select(releases, "development"), "v0.8.11.dev10")
        self.assertEqual(release.select(releases, None), "v0.8.11.dev10")
        releases.append({"tag_name": "v0.8.11", "prerelease": False, "draft": False})
        self.assertEqual(release.select(releases, None), "v0.8.11")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        env = patch.dict(os.environ, RUNNER_TEMP=tmp.name, GITHUB_OUTPUT="result",
                         GITHUB_STEP_SUMMARY="summary", GITHUB_EVENT_NAME="schedule",
                         RETRY_STABLE="", RETRY_DEVELOPMENT="")
        env.start()
        self.addCleanup(env.stop)
        git("init", "-q", "-b", "main")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("init", "--bare", "-q", "remote.git")
        git("remote", "add", "origin", str(Path("remote.git").resolve()))
        Path(".github/workflows").mkdir(parents=True)
        self.workflow = Path(".github/workflows/ci.yml")
        self.workflow.write_text("original")
        Path("scheduler").write_text("original")
        Path("omlx").mkdir()
        self.version = Path("omlx/_version.py")
        self.version.write_text('__version__ = "0.8.10.dev1"')
        git("add", ".github", "scheduler", "omlx")
        git("commit", "-qm", "original")
        git("switch", "-qc", "downstream")
        Path("scheduler").write_text("patched")
        git("commit", "-qam", "downstream")
        self.base = git("rev-parse", "HEAD")
        git("switch", "-q", "main")

    def test_clean_candidate_and_repeat(self):
        self.workflow.write_text("incoming")
        self.version.write_text('__version__ = "1.0.0"')
        Path("new").write_text("upstream")
        git("add", "new")
        git("commit", "-qam", "release")
        version = git("rev-parse", "HEAD")
        with patch.object(release, "latest", return_value="v1.0.0"), patch.object(
            release, "resolve", return_value=(self.base, version)
        ):
            release.prepare("stable")
            receipt = Path("result").read_text().strip().removeprefix("receipt=")
            commit = release.publish("stable", receipt)
            name = f"candidates/stable/v1.0.0-{self.base[:12]}"
            ref = f"refs/heads/{name}"
            git("fetch", "-q", "origin", ref)
            self.assertEqual(git("show", "FETCH_HEAD:scheduler"), "patched")
            self.assertEqual(git("show", "FETCH_HEAD:new"), "upstream")
            self.assertEqual(git("show", f"FETCH_HEAD:{self.workflow}"), "original")
            self.assertEqual(git("rev-parse", "FETCH_HEAD^{tree}"), receipt.split()[-1])
            Path("result").unlink()
            release.prepare("stable")
            self.assertFalse(Path("result").exists())

            os.environ.update(GITHUB_EVENT_NAME="workflow_dispatch", RETRY_STABLE=self.base)
            with self.assertRaisesRegex(ValueError, "original candidate"):
                release.prepare("stable")
            os.environ["RETRY_STABLE"] = commit
            git("worktree", "remove", "--force", "candidate")
            release.prepare("stable")
            self.assertEqual(Path("result").read_text(), f"receipt={receipt}\n")
            self.assertEqual(release.publish("stable", receipt), commit)

            target = "refs/heads/downstream"
            backup = f"refs/heads/rollback/{self.base}"
            git("push", "-q", "origin", f"{self.base}:{target}")
            with self.assertRaisesRegex(ValueError, "after macOS"):
                release.promote("stable", receipt, self.base)
            self.assertEqual(git("ls-remote", "origin", backup), "")
            self.assertEqual(git("ls-remote", "origin", target), f"{self.base}\t{target}")
            release.promote("stable", receipt, commit)
            self.assertEqual(git("ls-remote", "origin", backup), f"{self.base}\t{backup}")
            self.assertEqual(git("ls-remote", "origin", target), f"{commit}\t{target}")

    def test_corrected_candidate_preserves_the_failed_candidate(self):
        Path("new").write_text("upstream\n")
        git("add", "new")
        git("commit", "-qm", "release")
        version = git("rev-parse", "HEAD")
        correction = Path.cwd() / "correction.patch"
        with patch.object(release, "latest", return_value="v1.0.0"), patch.object(
            release, "resolve", return_value=(self.base, version)
        ), patch.object(release, "candidate_patch", return_value=correction):
            release.prepare("stable")
            receipt = Path("result").read_text().strip().removeprefix("receipt=")
            original = release.publish("stable", receipt)
            git("worktree", "remove", "--force", "candidate")
            Path("result").unlink()
            correction.write_text("--- a/new\n+++ b/new\n@@ -1 +1 @@\n-upstream\n+corrected\n")
            release.prepare("stable")
            receipt = Path("result").read_text().strip().removeprefix("receipt=")
            fixed = release.publish("stable", receipt)
            self.assertEqual(git("show", f"{fixed}:new"), "corrected")
            ref = f"refs/heads/candidates/stable/v1.0.0-{self.base[:12]}"
            self.assertEqual(git("ls-remote", "origin", ref), f"{original}\t{ref}")

    def test_concurrent_update_prevents_both_writes(self):
        self.version.write_text('__version__ = "1.0.0"')
        Path("new").write_text("upstream")
        git("add", "new")
        git("commit", "-qam", "release")
        version = git("rev-parse", "HEAD")
        with patch.object(release, "latest", return_value="v1.0.0"), patch.object(
            release, "resolve", return_value=(self.base, version)
        ):
            release.prepare("stable")
            receipt = Path("result").read_text().strip().removeprefix("receipt=")
            commit = release.publish("stable", receipt)
            target = "refs/heads/downstream"
            git("push", "-q", "origin", f"{version}:{target}")
            with self.assertRaises(subprocess.CalledProcessError):
                release.promote("stable", receipt, commit)
            self.assertEqual(git("ls-remote", "origin", target), f"{version}\t{target}")
            self.assertEqual(git("ls-remote", "origin", "refs/heads/rollback/*"), "")

    def test_newest_development_candidate_advances_downstream(self):
        self.version.write_text('__version__ = "0.8.10.dev2"')
        git("commit", "-qam", "development")
        version = git("rev-parse", "HEAD")
        target = "refs/heads/downstream"
        git("push", "-q", "origin", f"{self.base}:{target}")
        with patch.object(release, "latest", return_value="v0.8.10.dev2") as latest, patch.object(
            release, "resolve", return_value=(self.base, version)
        ):
            release.prepare("development")
            receipt = Path("result").read_text().strip().removeprefix("receipt=")
            commit = release.publish("development", receipt)
            latest.return_value = "v0.8.10"
            release.promote("development", receipt, commit)
            self.assertEqual(git("ls-remote", "origin", target), f"{self.base}\t{target}")
            latest.return_value = "v0.8.10.dev2"
            release.promote("development", receipt, commit)
            self.assertEqual(git("ls-remote", "origin", target), f"{commit}\t{target}")

    def test_older_stable_release_cannot_replace_development(self):
        with patch.object(release, "latest", return_value="v0.8.9"), patch.object(
            release, "resolve", return_value=(self.base, git("rev-parse", "HEAD"))
        ):
            release.prepare("stable")
        self.assertFalse(Path("result").exists())
        self.assertIn("Skipping an older release", Path("summary").read_text())

    def test_conflict_has_no_candidate(self):
        Path("scheduler").write_text("incompatible")
        git("commit", "-qam", "release")
        with self.assertRaises(subprocess.CalledProcessError):
            release.merge(self.base, git("rev-parse", "HEAD"))
        self.assertIn("scheduler", Path("summary").read_text())
        self.assertEqual(git("ls-remote", "origin"), "")

    def test_moved_tag_has_no_candidate(self):
        with patch.object(release, "latest", return_value="v1.0.0"), patch.object(
            release, "resolve", return_value=(self.base, "changed")
        ):
            with self.assertRaisesRegex(ValueError, "moved"):
                release.publish("stable", f"v1.0.0 {self.base} old tree")
        self.assertEqual(git("ls-remote", "origin"), "")


class CapacityTests(unittest.TestCase):
    def test_dispatch_only_for_unassigned_candidates(self):
        stable, dev = "a" * 40, "b" * 40
        job = dict(name=f"App {stable}", id=11, labels=["macos-26"], conclusion="cancelled",
                   runner_id=0, steps=[])
        failed = dict(job, name=f"App {dev}", id=12, runner_id=17, conclusion="failure",
                      steps=[{"conclusion": "failure"}])
        blocked = dict(job, name=f"Python 3.11 {dev}", id=13)
        result = {"total_count": 3, "jobs": [job, blocked, failed]}
        annotations = [
            {"annotation_level": "failure", "message": "The job was not acquired by Runner of type hosted"}
        ]
        responses = {
            "actions/runs/5/attempts/1/jobs?per_page=100": result,
            "check-runs/11/annotations": annotations,
            "check-runs/13/annotations": annotations,
            "git/ref/heads/main": {"object": {"sha": "current"}},
        }
        with patch.dict(os.environ, STABLE=stable, DEVELOPMENT=dev, GITHUB_RUN_ID="5",
                        GITHUB_RUN_ATTEMPT="1", GITHUB_SHA="current"), patch.object(
            runner_retry, "api", side_effect=responses.__getitem__
        ), patch.object(subprocess, "run") as dispatch:
            runner_retry.retry()
            dispatch.assert_called_once_with(
                ["gh", "workflow", "run", "downstream.yml", "--repo", release.FORK,
                 "--ref", "main", "-f", f"retry_stable={stable}"], check=True
            )
            responses["git/ref/heads/main"]["object"]["sha"] = "newer"
            dispatch.reset_mock()
            runner_retry.retry()
            dispatch.assert_not_called()
        cancelled = [
            {"annotation_level": "notice", "message": "Due to capacity constraints, expect a delay."},
            {"annotation_level": "failure", "message": "Cancelled by user"},
        ]
        with patch.object(runner_retry, "api", return_value=cancelled):
            self.assertFalse(runner_retry.capacity_only([job], stable))
