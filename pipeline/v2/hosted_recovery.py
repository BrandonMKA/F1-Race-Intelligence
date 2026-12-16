"""Approval-gated GitHub recovery without deployment or release deletion."""

import argparse
import base64
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from pipeline.v2 import release_transport

BRANCH = "v2-recovery-state"
POINTER = "recovery-pointer.json"
PREFIX = "v2-recovery-"
HEX = re.compile(r"[0-9a-f]{64}")
GIT_HEX = re.compile(r"[0-9a-f]{40}")
GATES = (
    "V2_ARTIFACT_DATA_APPROVED",
    "V2_RUNNER_BUDGET_APPROVED",
    "V2_ROLLBACK_TESTED",
    "V2_DURABLE_RESTORE_TESTED",
    "V2_RELEASE_RESTORE_APPROVED",
    "V2_WEEKLY_RECOVERY_APPROVED",
    "V2_REMOTE_PROMOTION_APPROVED",
    "V2_RECOVERY_DISTRIBUTION_APPROVED",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def entry(transport, checkpoint):
    checksum = transport["asset_sha256"]
    row = dict(
        asset_sha256=checksum,
        bundle_id=transport["bundle_id"],
        bytes=transport["bytes"],
        snapshot=checkpoint["snapshot"],
        seasons=checkpoint["candidate_seasons"],
        tag=PREFIX + checksum,
    )
    validate_entry(row)
    return row


def validate_entry(row):
    require(
        set(row)
        == {"asset_sha256", "bundle_id", "bytes", "snapshot", "seasons", "tag"},
        "Unexpected recovery entry fields",
    )
    for name in ("asset_sha256", "bundle_id", "snapshot"):
        require(
            isinstance(row[name], str) and HEX.fullmatch(row[name]),
            "Invalid recovery identity",
        )
    require(row["tag"] == PREFIX + row["asset_sha256"], "Release tag mismatch")
    require(
        type(row["bytes"]) is int and 0 < row["bytes"] <= release_transport.ASSET_LIMIT,
        "Invalid release asset size",
    )
    years = row["seasons"]
    require(
        isinstance(years, list)
        and 1 <= len(years) <= 2
        and all(type(y) is int and 1950 <= y <= 2200 for y in years)
        and years == sorted(set(years)),
        "Invalid season window",
    )


def validate_pointer(pointer):
    require(
        set(pointer) == {"schema", "revision", "history", "publication_authorized"},
        "Unexpected pointer fields",
    )
    require(
        pointer["schema"] == 1 and pointer["publication_authorized"] is False,
        "Invalid pointer policy",
    )
    rows = pointer["history"]
    require(
        isinstance(rows, list)
        and 0 < len(rows) <= 500
        and type(pointer["revision"]) is int
        and pointer["revision"] == len(rows),
        "Invalid pointer history",
    )
    for row in rows:
        validate_entry(row)
    require(
        len({row["asset_sha256"] for row in rows}) == len(rows),
        "Duplicate recovery asset",
    )
    for before, after in zip(rows, rows[1:], strict=False):
        require(
            max(after["seasons"]) >= max(before["seasons"]), "Season window regression"
        )
    return pointer


def append(pointer, row):
    validate_entry(row)
    if pointer:
        validate_pointer(pointer)
    rows = [*pointer["history"], row] if pointer else [row]
    return validate_pointer(
        dict(schema=1, revision=len(rows), history=rows, publication_authorized=False)
    )


def retention(pointer):
    """Keep seed, active and two distinct predecessors; report only, never delete."""
    rows = validate_pointer(pointer)["history"]
    seen = set()
    protected = {rows[0]["tag"]}
    for row in reversed(rows):
        if row["snapshot"] not in seen and len(seen) < 3:
            seen.add(row["snapshot"])
            protected.add(row["tag"])
    eligible = (
        [r["tag"] for r in rows if r["tag"] not in protected] if len(seen) == 3 else []
    )
    return dict(
        distinct_protected_snapshots=len(seen),
        protected_tags=sorted(protected),
        eligible_for_review=eligible,
        blocked=[] if len(seen) == 3 else ["Need three distinct snapshots"],
        history_bytes=sum(r["bytes"] for r in rows),
        deletion_performed=False,
        current_seasons=rows[-1]["seasons"],
    )


class GitHub:
    def __init__(self, repo):
        require(
            re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo), "Invalid repository"
        )
        self.repo = repo
        self.base = f"repos/{repo}"

    def gh(self, args, payload=None):
        result = subprocess.run(
            ["gh", *args],
            input=json.dumps(payload) if payload is not None else None,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        )
        return result.stdout

    def api(self, suffix, method="GET", payload=None):
        args = ["api", "--method", method, f"{self.base}/{suffix}"]
        if payload is not None:
            args += ["--input", "-"]
        return json.loads(self.gh(args, payload))

    def verify_repository(self):
        record = json.loads(self.gh(["api", self.base]))
        require(
            record["private"] is False
            and record.get("visibility") == "public"
            and not record["archived"]
            and record["default_branch"] != BRANCH,
            "Requires an approved public repo with a separate recovery branch",
        )

    def head(self):
        value = self.api(f"git/ref/heads/{BRANCH}")["object"]["sha"]
        require(GIT_HEX.fullmatch(value), "Invalid pointer branch head")
        return value

    def read(self, head):
        # Read the pointer at the exact commit, not a moving branch.
        commit = self.api(f"git/commits/{head}")
        tree = self.api(f"git/trees/{commit['tree']['sha']}")
        require(not tree.get("truncated"), "Truncated pointer branch tree")
        matches = [item for item in tree["tree"] if item["path"] == POINTER]
        if not matches:
            return None
        require(
            len(matches) == 1
            and matches[0]["type"] == "blob"
            and matches[0]["mode"] == "100644",
            "Invalid pointer file",
        )
        blob = self.api(f"git/blobs/{matches[0]['sha']}")
        require(
            blob["encoding"] == "base64" and blob["size"] <= 1_000_000,
            "Invalid pointer blob",
        )
        return validate_pointer(json.loads(base64.b64decode(blob["content"])))

    def releases(self):
        pages = json.loads(
            self.gh(
                ["api", "--paginate", "--slurp", f"{self.base}/releases?per_page=100"]
            )
        )
        return [
            release
            for page in pages
            for release in page
            if release["tag_name"].startswith(PREFIX)
        ]

    def release(self, row):
        matches = [r for r in self.releases() if r["tag_name"] == row["tag"]]
        require(len(matches) <= 1, "Ambiguous release")
        return matches[0] if matches else None

    def download(self, row, output):
        validate_entry(row)
        release = self.release(row)
        require(
            release and not release["draft"] and release["prerelease"],
            "Missing qualified recovery release",
        )
        assets = release["assets"]
        require(
            len(assets) == 1
            and assets[0]["name"] == "recovery.zip"
            and assets[0]["size"] == row["bytes"]
            and assets[0]["state"] == "uploaded",
            "Unexpected release contents",
        )
        require(not output.exists(), "Download destination already exists")
        self.gh(
            [
                "release",
                "download",
                row["tag"],
                "--repo",
                self.repo,
                "--pattern",
                "recovery.zip",
                "--output",
                str(output),
            ]
        )
        require(
            output.stat().st_size == row["bytes"]
            and release_transport.sha(output) == row["asset_sha256"],
            "Downloaded recovery checksum differs",
        )

    def upload(self, row, asset, source_commit, max_bytes):
        validate_entry(row)
        require(GIT_HEX.fullmatch(source_commit), "Invalid source commit")
        require(
            asset.name == "recovery.zip"
            and asset.stat().st_size == row["bytes"]
            and release_transport.sha(asset) == row["asset_sha256"],
            "Changed upload asset",
        )
        releases = self.releases()
        matches = [r for r in releases if r["tag_name"] == row["tag"]]
        require(len(matches) <= 1, "Ambiguous recovery release")
        used = sum(a["size"] for r in releases for a in r["assets"])
        require(
            used + (0 if matches else row["bytes"]) <= max_bytes,
            "Approved remote storage budget exceeded",
        )
        if matches:
            # Never overwrite or remove an existing asset. Download must verify it.
            return
        self.gh(
            [
                "release",
                "create",
                row["tag"],
                str(asset),
                "--repo",
                self.repo,
                "--target",
                source_commit,
                "--prerelease",
                "--title",
                row["tag"],
                "--notes",
                "Recovery data only. Not a website deployment.",
            ]
        )

    def advance(self, expected_head, pointer):
        validate_pointer(pointer)
        require(
            self.head() == expected_head, "Recovery pointer changed before promotion"
        )
        parent = self.api(f"git/commits/{expected_head}")
        content = json.dumps(pointer, sort_keys=True, indent=2) + "\n"
        tree = self.api(
            "git/trees",
            "POST",
            dict(
                base_tree=parent["tree"]["sha"],
                tree=[dict(path=POINTER, mode="100644", type="blob", content=content)],
            ),
        )
        commit = self.api(
            "git/commits",
            "POST",
            dict(
                message=f"Advance recovery generation {pointer['revision']}",
                tree=tree["sha"],
                parents=[expected_head],
            ),
        )
        # Fast-forward only: concurrent promotions cannot both succeed.
        require(
            self.head() == expected_head, "Recovery pointer changed during promotion"
        )
        result = self.api(
            f"git/refs/heads/{BRANCH}", "PATCH", dict(sha=commit["sha"], force=False)
        )
        require(
            result["object"]["sha"] == commit["sha"]
            and self.read(commit["sha"]) == pointer,
            "Remote promotion receipt mismatch",
        )
        return commit["sha"]


def restored_entry(asset, row, dest):
    validate_entry(row)
    require(asset.stat().st_size == row["bytes"], "Asset size changed")
    release_transport.restore(asset, row["asset_sha256"], row["bundle_id"], dest)
    checkpoint = json.loads((dest / "state/checkpoint.json").read_bytes())
    require(entry(row, checkpoint) == row, "Recovery checkpoint differs from pointer")
    return checkpoint


def promote(
    remote,
    head,
    pointer,
    asset,
    row,
    source_commit,
    max_bytes,
    work,
    *,
    restore=restored_entry,
):
    """Upload, independently download and verify, then atomically advance pointer."""
    proposed = append(pointer, row)
    require(
        remote.head() == head and remote.read(head) == pointer,
        "Recovery pointer changed",
    )
    restore(asset, row, work / "local-proof")
    remote.upload(row, asset, source_commit, max_bytes)
    downloaded = work / "remote-recovery.zip"
    remote.download(row, downloaded)
    restore(downloaded, row, work / "remote-proof")
    commit = remote.advance(head, proposed)
    return dict(
        status="durable-recovery-promoted",
        commit=commit,
        active=row,
        retention=retention(proposed),
        publication_authorized=False,
        deployment_enabled=False,
    )


def approved_budget():
    require(
        all(os.environ.get(name) == "true" for name in GATES),
        "Hosted recovery approval gates are closed",
    )
    limit = int(os.environ.get("V2_REMOTE_RECOVERY_MAX_BYTES", "0"))
    require(
        0 < limit <= 20_000_000_000,
        "Set an explicit remote recovery budget (maximum 20 GB)",
    )
    return limit


def run_week(remote, root, trigger, source_commit, max_bytes, work, *, now=None):
    from pipeline.v2 import weekly_candidate, weekly_cycle
    from pipeline.v2.operations import EASTERN, should_run

    now = now or datetime.now(EASTERN)
    head = remote.head()
    pointer = remote.read(head)
    require(pointer is not None, "Bootstrap the dedicated recovery branch first")
    row = pointer["history"][-1]
    asset = work / "input.zip"
    remote.download(row, asset)
    restored = work / "restored"
    restored_entry(asset, row, restored)
    operations = json.loads((restored / "state/operations.json").read_bytes())
    if not should_run(trigger, now, operations):
        return dict(
            status="skipped", publication_authorized=False, deployment_enabled=False
        )
    weekly_cycle.baseline_snapshot(restored, restored / "state/snapshots")
    bundle = json.loads((restored / "bundle.json").read_bytes())
    frontend = root / "frontend"
    weekly_candidate.prepare_runner(
        restored / "state",
        restored / "detail",
        bundle["detail_sha256"],
        frontend / "public",
    )
    build_env = {
        k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")
    }
    subprocess.run(["npm", "ci", "--prefix", str(frontend)], check=True, env=build_env)
    for args in (
        [
            "node",
            "--test",
            *[str(p) for p in sorted((frontend / "tests").glob("*.test.mjs"))],
        ],
        ["npm", "run", "lint"],
        ["npm", "run", "build"],
    ):
        subprocess.run(args, cwd=frontend, check=True, env=build_env)
    output = work / "cycle"
    result = weekly_cycle.cycle(
        asset,
        row["asset_sha256"],
        row["bundle_id"],
        frontend / "dist",
        output,
        trigger,
        now,
    )
    if result["status"] == "skipped":
        return result
    require(
        result["status"] == "qualified-local-candidate"
        and result["publication_authorized"] is False,
        "Weekly candidate not qualified",
    )
    checkpoint = json.loads((output / "incoming/checkpoint.json").read_bytes())
    candidate = entry(result["transport"], checkpoint)
    require(
        result["qualification"]["delivery"]["full_snapshot"] == candidate["snapshot"],
        "Delivery identity mismatch",
    )
    require(
        max(row["seasons"]) <= max(candidate["seasons"]) <= max(row["seasons"]) + 1,
        "Unexpected annual recovery transition",
    )
    require(
        all(
            int(event[:4]) < min(candidate["seasons"])
            for event in result["omitted_detail_bytes"]
        ),
        "Attempted to expire protected detail",
    )
    target = work / "recovery.zip"
    (output / "next.zip").rename(target)
    response = promote(
        remote, head, pointer, target, candidate, source_commit, max_bytes, work
    )
    response["omitted_detail_bytes"] = result["omitted_detail_bytes"]
    response["rotation"] = {
        "previous_seasons": row["seasons"],
        "seasons": candidate["seasons"],
        "rotated": row["seasons"] != candidate["seasons"],
        "source_deletion_authorized": False,
    }
    response["website_bytes"] = result["qualification"]["delivery"]["bytes"]
    return response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["seed-manifest", "bootstrap", "run", "status"]
    )
    parser.add_argument("--seed", type=Path, default=Path(".review/weekly-seed"))
    parser.add_argument("--repo", default=os.environ.get("GH_REPO"))
    parser.add_argument("--source-commit", default=os.environ.get("GITHUB_SHA"))
    parser.add_argument("--expected-head")
    parser.add_argument("--trigger", default="manual")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = Path.cwd().resolve(strict=True)
    if args.action in ("seed-manifest", "bootstrap"):
        seed = json.loads((args.seed / "seed.json").read_bytes())
        row = entry(
            seed["transport"],
            dict(snapshot=seed["snapshot"], candidate_seasons=seed["protected"]),
        )
        asset = (args.seed / "recovery.zip").resolve(strict=True)
        require(
            asset.stat().st_size == row["bytes"]
            and release_transport.sha(asset) == row["asset_sha256"],
            "Seed checksum mismatch",
        )
        if args.action == "seed-manifest":
            print(json.dumps(append(None, row), indent=2))
            return
    if args.action in ("bootstrap", "run") and not args.apply:
        print("Preview only. No GitHub requests, uploads, provider calls or changes.")
        return
    require(args.repo, "Specify GitHub repository")
    remote = GitHub(args.repo)
    if args.action == "status":
        head = remote.head()
        pointer = remote.read(head)
        print(
            json.dumps(
                dict(
                    head=head,
                    pointer=pointer,
                    retention=retention(pointer) if pointer else None,
                ),
                indent=2,
            )
        )
        return
    limit = approved_budget()
    remote.verify_repository()
    if args.action == "run":
        require(
            os.environ.get("GITHUB_ACTIONS") == "true",
            "Hosted run requires a disposable Actions runner",
        )
    require(
        args.source_commit and GIT_HEX.fullmatch(args.source_commit),
        "Pin the source commit",
    )
    require((root / ".review").is_dir(), "Create repository .review directory first")
    with tempfile.TemporaryDirectory(
        prefix="hosted-recovery-", dir=root / ".review"
    ) as tmp:
        work = Path(tmp).resolve(strict=True)
        if args.action == "bootstrap":
            require(
                args.expected_head and GIT_HEX.fullmatch(args.expected_head),
                "Pin existing dedicated branch head",
            )
            require(
                remote.head() == args.expected_head
                and remote.read(args.expected_head) is None,
                "Bootstrap requires an empty recovery pointer",
            )
            result = promote(
                remote,
                args.expected_head,
                None,
                asset,
                row,
                args.source_commit,
                limit,
                work,
            )
        else:
            result = run_week(
                remote, root, args.trigger, args.source_commit, limit, work
            )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
