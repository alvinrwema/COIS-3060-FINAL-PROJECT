
import os
import re
import csv
import time
import argparse
import json
from pathlib import Path
from collections import Counter

import pandas as pd
import requests
from dotenv import load_dotenv

from rq2_collect import request

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

RQ1_FILE = ROOT / "results/RQ1/outdated_cases.csv"
PR_FILE = ROOT / "results/RQ2/dependabot_prs.csv"

MATCH_FILE = ROOT / "results/RQ2/matched_updates.csv"
SCAN_FILE = ROOT / "results/RQ2/pr_filter_scan.csv"

API = "https://api.github.com"

CACHE_DIR = ROOT / "cache/rq2_pr_files"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

REPO_SCAN_FILE = ROOT / "results/RQ2/repository_scan.csv"


MATCH_FIELDS = [
    "original_repo",
    "canonical_repo",
    "pr_number",
    "pr_title",
    "workflow",
    "action",
    "old_version",
    "new_version",
    "old_major",
    "new_major",
    "changed_occurrences",
    "rq1_commit",
    "rq1_used",
    "rq1_latest",
    "match_type",
    "pr_url"
]

SCAN_FIELDS = [
    "canonical_repo",
    "pr_number",
    "candidate_type",
    "workflow_files",
    "major_upgrades",
    "rq1_matches",
    "status",
    "error"
]

USES_PATTERN = re.compile(
    r"""uses:\s*['"]?([A-Za-z0-9_.\-/]+)@([^\s'"#]+)"""
)


def major(version):
    match = re.fullmatch(
        r"v?(\d+)(?:\.\d+)*", str(version)
    )
    return int(match.group(1)) if match else None


def append_rows(path, fields, rows):
    if not rows:
        return

    new_file = (
        not path.exists()
        or path.stat().st_size == 0
    )

    with path.open(
        "a", newline="", encoding="utf-8"
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=fields
        )

        if new_file:
            writer.writeheader()

        writer.writerows(rows)


def get_files(repo, number):
    cache_file = CACHE_DIR / (
        repo.replace("/", "__") + f"__{number}.json"
    )

    if cache_file.exists():
        try:
            return json.loads(
                cache_file.read_text(encoding="utf-8")
            )
        except (ValueError, OSError):
            pass

    url = f"{API}/repos/{repo}/pulls/{number}/files"
    params = {"per_page": 100}
    files = []

    while url:
        response = request(url, params)
        files.extend(response.json())

        url = response.links.get(
            "next", {}
        ).get("url")

        params = None

    if len(files) < 3000 and all(
        f.get("patch")
        for f in files
        if f["filename"].startswith(".github/workflows/")
        and f["filename"].endswith((".yml", ".yaml"))
    ):
        temp = cache_file.with_suffix(".tmp")
        temp.write_text(
            json.dumps(files), encoding="utf-8"
        )
        temp.replace(cache_file)

    return files


def extract_upgrades(patch):
    removed = Counter()
    added = Counter()

    for line in patch.splitlines():
        if line.startswith(("+++", "---")):
            continue

        if not line.startswith(("+", "-")):
            continue

        content = line[1:].strip()

        if content.startswith("#"):
            continue

        match = USES_PATTERN.search(content)

        if not match:
            continue

        action, version = match.groups()
        key = (action.lower(), version)

        if line.startswith("-"):
            removed[key] += 1
        else:
            added[key] += 1

    # Cancel unchanged references appearing on both sides.
    old = removed - added
    new = added - removed

    upgrades = []

    for (action, old_version), count in old.items():
        targets = [
            (version, n)
            for (name, version), n in new.items()
            if name == action
        ]

        sources = [
            version
            for name, version in old
            if name == action
        ]

        # Avoid guessing ambiguous version transitions.
        if len(targets) != 1 or len(sources) != 1:
            continue

        new_version, new_count = targets[0]

        old_major = major(old_version)
        new_major = major(new_version)

        if old_major is None or new_major is None:
            continue

        if new_major <= old_major:
            continue

        upgrades.append({
            "action": action,
            "old_version": old_version,
            "new_version": new_version,
            "old_major": old_major,
            "new_major": new_major,
            "changed_occurrences": min(
                count, new_count
            )
        })

    return upgrades


def candidate_type(row, actions):
    title = str(row["title"]).lower()

    known = actions.get(
        row["original_repo"], set()
    )

    if any(a.lower() in title for a in known):
        return "action_name_match"

    if "group" in title:
        return "grouped_update"

    if ".github/workflows" in title:
        return "workflow_update"

    return "other"


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit", type=int, default=0
    )

    parser.add_argument(
        "--include-other", action="store_true"
    )

    parser.add_argument(
        "--repo-limit", type=int, default=50
    )

    parser.add_argument(
        "--delay", type=float, default=0.25
    )

    args = parser.parse_args()

    rq1 = pd.read_csv(RQ1_FILE)
    prs = pd.read_csv(PR_FILE)

    scan = pd.read_csv(REPO_SCAN_FILE)

    sample = (
        scan["original_repo"]
        .drop_duplicates()
        .head(args.repo_limit)
    )

    prs = prs[
        prs["original_repo"].isin(sample)
    ].copy()

    print("Selected repositories:", len(sample))
    print("PRs in selected sample:", len(prs))


    actions = rq1.groupby(
        "repo"
    )["action"].apply(set).to_dict()

    rq1["action"] = rq1["action"].str.lower()

    prs["candidate_type"] = prs.apply(
        lambda row: candidate_type(row, actions),
        axis=1
    )

    if not args.include_other:
        prs = prs[
            prs["candidate_type"] != "other"
        ]

    completed = set()

    if SCAN_FILE.exists():
        previous = pd.read_csv(SCAN_FILE)

        completed = set(zip(
            previous.loc[
                previous["status"] == "complete",
                "canonical_repo"
            ],
            previous.loc[
                previous["status"] == "complete",
                "pr_number"
            ]
        ))

    prs = prs[
        ~prs.apply(
            lambda row: (
                row["canonical_repo"],
                row["pr_number"]
            ) in completed,
            axis=1
        )
    ]

    if args.limit > 0:
        prs = prs.head(args.limit)

    print("PRs to inspect:", len(prs))

    for i, (_, pr) in enumerate(
        prs.iterrows(), 1
    ):
        repo = pr["canonical_repo"]
        number = int(pr["pr_number"])

        print(
            f"\n[{i}/{len(prs)}] {repo} #{number}"
        )

        try:
            files = get_files(repo, number)

            matches = []
            workflow_count = 0
            upgrade_count = 0
            missing_patch = False

            for file in files:
                path = file["filename"]

                if not path.startswith(
                    ".github/workflows/"
                ):
                    continue

                if not path.endswith(
                    (".yml", ".yaml")
                ):
                    continue

                workflow_count += 1

                if not file.get("patch"):
                    missing_patch = True
                    continue

                upgrades = extract_upgrades(
                    file["patch"]
                )

                upgrade_count += len(upgrades)

                for upgrade in upgrades:
                    relevant = rq1[
                        (rq1["repo"] ==
                         pr["original_repo"]) &
                        (rq1["path"] == path) &
                        (rq1["action"] ==
                         upgrade["action"]) &
                        (rq1["used"] ==
                         upgrade["old_major"])
                    ]

                    for _, record in relevant.iterrows():
                        if (
                            upgrade["new_major"]
                            == record["latest"]
                        ):
                            match_type = "exact_major"
                        elif (
                            upgrade["new_major"]
                            > record["latest"]
                        ):
                            match_type = "beyond_rq1_latest"
                        else:
                            match_type = "partial_upgrade"

                        matches.append({
                            "original_repo":
                                pr["original_repo"],
                            "canonical_repo": repo,
                            "pr_number": number,
                            "pr_title": pr["title"],
                            "workflow": path,
                            **upgrade,
                            "rq1_commit": record["commit"],
                            "rq1_used": record["used"],
                            "rq1_latest": record["latest"],
                            "match_type": match_type,
                            "pr_url": pr["url"]
                        })

            append_rows(
                MATCH_FILE,
                MATCH_FIELDS,
                matches
            )

            status = (
                "partial"
                if missing_patch or len(files) >= 3000
                else "complete"
            )

            append_rows(SCAN_FILE, SCAN_FIELDS, [{
                "canonical_repo": repo,
                "pr_number": number,
                "candidate_type": pr["candidate_type"],
                "workflow_files": workflow_count,
                "major_upgrades": upgrade_count,
                "rq1_matches": len(matches),
                "status": status,
                "error": ""
            }])

            print("Workflow files:", workflow_count)
            print("Major upgrades:", upgrade_count)
            print("RQ1 matches:", len(matches))
            print("Status:", status)

        except (
            requests.RequestException,
            RuntimeError
        ) as e:
            append_rows(SCAN_FILE, SCAN_FIELDS, [{
                "canonical_repo": repo,
                "pr_number": number,
                "candidate_type": pr["candidate_type"],
                "workflow_files": "",
                "major_upgrades": "",
                "rq1_matches": "",
                "status": "error",
                "error": str(e)
            }])

            print("Error:", e)

        time.sleep(max(0, args.delay))

    print("\nFiltering finished.")


if __name__ == "__main__":
    main()
