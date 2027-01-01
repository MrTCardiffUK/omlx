"""Retry a candidate once if GitHub could not allocate its hosted Macs."""

import json
import os
import subprocess

from release import CHANNELS, FORK, report


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{FORK}/{path}"]))


def capacity_only(jobs, candidate):
    blocked = [job for job in jobs if candidate in job["name"] and job["conclusion"] != "success"]
    if not blocked:
        return False
    for job in blocked:
        if job["conclusion"] not in ("cancelled", "failure") or job["runner_id"] or job["steps"]:
            return False
        if not any(label.startswith("macos-") for label in job["labels"]):
            return False
        annotations = api(f"check-runs/{job['id']}/annotations")
        failures = [a["message"].lower() for a in annotations if a["annotation_level"] == "failure"]
        if not failures or not all(
            "job was not acquired by runner" in message or "due to capacity constraints" in message
            for message in failures
        ):
            return False
    return True


def retry():
    run = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    result = api(f"actions/runs/{run}/attempts/{attempt}/jobs?per_page=100")
    jobs = result["jobs"]
    if len(jobs) != result["total_count"]:
        raise ValueError("Incomplete job list")
    fields = []
    for channel in CHANNELS:
        candidate = os.environ[channel.upper()]
        if candidate and capacity_only(jobs, candidate):
            fields.extend(["-f", f"retry_{channel}={candidate}"])
    if fields:
        if api("git/ref/heads/main")["object"]["sha"] != os.environ["GITHUB_SHA"]:
            report("Main advanced. Leave the newer release run in the queue.")
            return
        subprocess.run(["gh", "workflow", "run", "downstream.yml", "--repo", FORK,
                        "--ref", "main", *fields], check=True)
        report("Requested one capacity retry for " + ", ".join(fields[1::2]) + ".")
    else:
        report("No confirmed runner shortage. Review the failed checks.")


if __name__ == "__main__":
    retry()
