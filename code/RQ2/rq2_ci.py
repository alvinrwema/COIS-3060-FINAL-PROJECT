
import json
from functools import lru_cache
import time
from pathlib import Path

import pandas as pd
import requests

from rq2_collect import request

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/RQ2"

MATCH_FILE = OUTPUT / "matched_updates.csv"
CI_FILE = OUTPUT / "dependabot_ci_results.csv"
EVIDENCE_FILE = OUTPUT / "ci_evidence.json"

API = "https://api.github.com"


@lru_cache(maxsize=4096)
def get_commit_date(repo, sha):
    url = f"{API}/repos/{repo}/commits/{sha}"
    return get_json(url)["commit"]["committer"]["date"]


def get_json(url, params=None):
    return request(url, params).json()


def paginate(url, key, params=None):
    items = []

    while url:
        response = request(url, params)
        data = response.json()

        items.extend(data[key])

        url = response.links.get(
            "next", {}
        ).get("url")

        params = None

    return items


@lru_cache(maxsize=1024)
def inspect_commit(repo, sha):
    base = f"{API}/repos/{repo}"

    checks = paginate(
        f"{base}/commits/{sha}/check-runs",
        "check_runs",
        {"per_page": 100, "filter": "all"}
    )

    runs = paginate(
        f"{base}/actions/runs",
        "workflow_runs",
        {"head_sha": sha, "per_page": 100}
    )

    statuses = paginate(
        f"{base}/commits/{sha}/status",
        "statuses",
        {"per_page": 100}
    )

    return {
        "sha": sha,
        "checks": checks,
        "workflow_runs": runs,
        "statuses": statuses
    }


def classify_evidence(evidence):
    conclusions = [
        c.get("conclusion")
        for c in evidence["checks"]
    ]

    conclusions += [
        r.get("conclusion")
        for r in evidence["workflow_runs"]
    ]

    conclusions += [
        s.get("state")
        for s in evidence["statuses"]
    ]

    if not conclusions:
        return "no_evidence"

    failures = {
        "failure",
        "error",
        "timed_out",
        "startup_failure"
    }

    if any(c in failures for c in conclusions):
        return "failure_signal"

    if all(c == "success" for c in conclusions):
        return "success_signal"

    return "mixed_or_incomplete"


def main():
    matches = pd.read_csv(MATCH_FILE)

    scan = pd.read_csv(OUTPUT / "repository_scan.csv")

    sample = (
        scan["original_repo"]
        .drop_duplicates()
        .head(50)
    )

    matches = matches[
        matches["original_repo"].isin(sample)
    ].drop_duplicates()

    print("Selected repositories:", len(sample))
    print("Matched records:", len(matches))

    groups = matches.groupby([
        "canonical_repo",
        "pr_number"
    ])

    rows = []
    evidence_records = []

    if CI_FILE.exists():
        rows = (
            pd.read_csv(CI_FILE)
            .fillna("")
            .to_dict("records")
        )

    if EVIDENCE_FILE.exists():
        with EVIDENCE_FILE.open(
            encoding="utf-8"
        ) as file:
            evidence_records = json.load(file)

    valid_keys = {
        (repo, int(number))
        for repo, number in groups.groups
    }

    rows = [
        r for r in rows
        if (r["canonical_repo"],
            int(r["pr_number"])) in valid_keys
    ]

    evidence_records = [
        e for e in evidence_records
        if (e["repo"],
            int(e["pr_number"])) in valid_keys
    ]

    evidence_keys = {
        (e["repo"], int(e["pr_number"]))
        for e in evidence_records
    }

    completed = {
        (r["canonical_repo"], int(r["pr_number"]))
        for r in rows
        if not r.get("error")
    } & evidence_keys

    print("Total matched PRs:", len(groups))
    print("Previously completed:", len(completed))
    print("Remaining:", len(groups) - len(completed))

    for (repo, number), group in groups:
        key = (repo, int(number))

        if key in completed:
            continue

        rows = [
            r for r in rows
            if (r["canonical_repo"],
                int(r["pr_number"])) != key
        ]

        evidence_records = [
            e for e in evidence_records
            if (e["repo"],
                int(e["pr_number"])) != key
        ]

        print(f"\n{repo} #{number}")

        base = f"{API}/repos/{repo}"

        row = {
            "canonical_repo": repo,
            "pr_number": number,
            "matched_records": len(group),
            "classification": "inconclusive"
        }

        try:
            pr = get_json(
                f"{base}/pulls/{number}"
            )

            row.update({
                "title": pr["title"],
                "created_at": pr["created_at"],
                "merged": pr["merged"],
                "merged_at": pr["merged_at"],
                "base_sha": pr["base"]["sha"],
                "head_sha": pr["head"]["sha"],
                "merge_sha": pr["merge_commit_sha"],
                "pr_url": pr["html_url"]
            })

            snapshot_dates = []

            for sha in group["rq1_commit"].unique():
                snapshot_dates.append(
                    get_commit_date(repo, sha)
                )

            row["snapshot_dates"] = ";".join(
                sorted(snapshot_dates)
            )

            created = pd.Timestamp(pr["created_at"])

            relations = set()

            for date in snapshot_dates:
                snapshot = pd.Timestamp(date)

                if created > snapshot:
                    relations.add("after_snapshot")
                elif created < snapshot:
                    relations.add("before_snapshot")
                else:
                    relations.add("same_time")

            row["date_relation"] = ";".join(
                sorted(relations)
            )

            head = inspect_commit(
                repo, pr["head"]["sha"]
            )

            row.update({
                "head_checks": len(head["checks"]),
                "head_runs": len(head["workflow_runs"]),
                "head_statuses": len(head["statuses"]),
                "head_signal": classify_evidence(head)
            })

            merge = None

            if pr["merged"] and pr["merge_commit_sha"]:
                if pr["merge_commit_sha"] == pr["head"]["sha"]:
                    merge = head
                else:
                    merge = inspect_commit(
                        repo, pr["merge_commit_sha"]
                    )

                row.update({
                    "merge_checks": len(merge["checks"]),
                    "merge_runs": len(merge["workflow_runs"]),
                    "merge_statuses": len(merge["statuses"]),
                    "merge_signal": classify_evidence(merge)
                })

            row["error"] = ""

            evidence_records.append({
                "repo": repo,
                "pr_number": int(number),
                "head": head,
                "merge": merge
            })

            print("Date relation:", row["date_relation"])
            print("Merged:", row["merged"])
            print("Head checks:", row["head_checks"])
            print("Head runs:", row["head_runs"])
            print("Head statuses:", row["head_statuses"])
            print("Head signal:", row["head_signal"])
            print("Merge signal:",
                  row.get("merge_signal", "not_applicable"))

        except (
            requests.RequestException,
            RuntimeError
        ) as error:
            row["error"] = str(error)
            print("Error:", error)

        rows.append(row)

        pd.DataFrame(rows).to_csv(
            CI_FILE, index=False
        )

        with EVIDENCE_FILE.open(
            "w", encoding="utf-8"
        ) as file:
            json.dump(
                evidence_records,
                file,
                indent=2
            )

        time.sleep(0.25)

    print("\nCI evidence collection finished.")
    print("Results:", CI_FILE)
    print("Evidence:", EVIDENCE_FILE)


if __name__ == "__main__":
    main()
