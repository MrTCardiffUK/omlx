import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import release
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

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        env = patch.dict(os.environ, RUNNER_TEMP=tmp.name, GITHUB_OUTPUT="result",
                         GITHUB_STEP_SUMMARY="summary")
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
        git("add", ".github", "scheduler")
        git("commit", "-qm", "original")
        git("switch", "-qc", "downstream")
        Path("scheduler").write_text("patched")
        git("commit", "-qam", "downstream")
        self.base = git("rev-parse", "HEAD")
        git("switch", "-q", "main")

    def test_clean_candidate_and_repeat(self):
        self.workflow.write_text("incoming")
        Path("new").write_text("upstream")
        git("add", "new")
        git("commit", "-qam", "release")
        version = git("rev-parse", "HEAD")
        with patch.object(release, "latest", return_value="v1.0.0"), patch.object(
            release, "resolve", return_value=(self.base, version)
        ):
            release.prepare("stable")
            receipt = Path("result").read_text().strip().removeprefix("receipt=")
            release.publish("stable", receipt)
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

    def test_conflict_has_no_candidate(self):
        Path("scheduler").write_text("incompatible")
        git("commit", "-qam", "release")
        with self.assertRaises(subprocess.CalledProcessError):
            release.merge(self.base, git("rev-parse", "HEAD"))
        self.assertIn("scheduler", Path("summary").read_text())
        self.assertEqual(git("ls-remote", "origin"), "")

    def test_moved_tag_has_no_candidate(self):
        with patch.object(release, "resolve", return_value=(self.base, "changed")):
            with self.assertRaisesRegex(ValueError, "moved"):
                release.publish("stable", f"v1.0.0 {self.base} old tree")
        self.assertEqual(git("ls-remote", "origin"), "")
