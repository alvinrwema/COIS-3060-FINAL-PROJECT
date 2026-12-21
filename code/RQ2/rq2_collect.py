
import os
import csv
import time
import argparse
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]

load_dotenv(ROOT / ".env")

TOKEN = os.getenv("GITHUB_TOKEN")

if not TOKEN:
    raise RuntimeError("GITHUB_TOKEN not found")

INPUT = ROOT / "results/RQ1/outdated_cases.csv"
OUTPUT = ROOT / "results/RQ2"

OUTPUT.mkdir(parents=True, exist_ok=True)

PR_FILE = OUTPUT / "dependabot_prs.csv"
REPO_FILE = OUTPUT / "repository_scan.csv"

API = "https://api.github.com"

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
})

PR_FIELDS = [
    "original_repo",
    "canonical_repo",
    "pr_number",
    "title",
    "author",
    "state",
    "created_at",
    "closed_at",
    "url"
]

REPO_FIELDS = [
    "original_repo",
    "canonical_repo",
    "total_prs",
    "retrieved_prs",
    "status",
    "error"
]


def request(url, params=None):
    for attempt in range(5):
        response = session.get(
            url, params=params, timeout=30
        )

        if response.status_code == 200:
            return response

        remaining = response.headers.get(
            "X-RateLimit-Remaining"
        )

        if response.status_code in (403, 429):
            retry = response.headers.get("Retry-After")

            if retry:
                wait = int(retry) + 1
            elif remaining == "0":
                reset = int(response.headers.get(
                    "X-RateLimit-Reset", time.time() + 60
                ))
                wait = max(1, reset - time.time() + 2)
            elif response.status_code == 429 or (
                "rate limit" in response.text.lower()
            ):
                wait = 60 * (attempt + 1)
            else:
                response.raise_for_status()

            print(f"Rate limited. Waiting {wait:.0f}s")
            time.sleep(wait)
            continue

        if response.status_code >= 500:
            time.sleep(2 ** attempt)
            continue

        response.raise_for_status()

    raise RuntimeError("API retry limit reached")


def append_rows(path, fields, rows):
    if not rows:
        return

    new_file = not path.exists() or path.stat().st_size == 0

    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)

        if new_file:
            writer.writeheader()

        writer.writerows(rows)


def completed_repositories():
    if not REPO_FILE.exists():
        return set()

    df = pd.read_csv(REPO_FILE)

    return set(
        df.loc[df["status"] == "complete", "original_repo"]
    )


def existing_prs():
    if not PR_FILE.exists():
        return set()

    df = pd.read_csv(PR_FILE)

    return set(zip(
        df["original_repo"],
        df["pr_number"]
    ))


def resolve_repository(repo):
    response = request(f"{API}/repos/{repo}")
    return response.json()["full_name"]


def collect_prs(original, canonical):
    url = f"{API}/search/issues"

    params = {
        "q": f"repo:{canonical} is:pr author:app/dependabot",
        "per_page": 100
    }

    rows = []
    total = None
    incomplete = False

    while url:
        response = request(url, params)
        data = response.json()

        if total is None:
            total = data["total_count"]

        incomplete |= data.get("incomplete_results", False)

        for pr in data["items"]:
            rows.append({
                "original_repo": original,
                "canonical_repo": canonical,
                "pr_number": pr["number"],
                "title": pr["title"],
                "author": pr["user"]["login"],
                "state": pr["state"],
                "created_at": pr["created_at"],
                "closed_at": pr["closed_at"],
                "url": pr["html_url"]
            })

        if len(rows) >= 1000:
            break

        url = response.links.get("next", {}).get("url")
        params = None

        time.sleep(3)

    unique = {
        row["pr_number"]: row for row in rows
    }

    rows = list(unique.values())

    complete = (
        not incomplete
        and total <= 1000
        and len(rows) == total
    )

    return rows, total, complete


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit", type=int, default=0,
        help="Maximum repositories to attempt; 0 means all"
    )

    args = parser.parse_args()

    df = pd.read_csv(INPUT)

    repos = df["repo"].value_counts().index.tolist()

    completed = completed_repositories()
    seen = existing_prs()

    pending = [
        repo for repo in repos if repo not in completed
    ]

    if args.limit > 0:
        pending = pending[:args.limit]

    print("Total RQ1 repositories:", len(repos))
    print("Already completed:", len(completed))
    print("Repositories in this run:", len(pending))

    for i, original in enumerate(pending, 1):
        canonical = ""

        print(f"\n[{i}/{len(pending)}] {original}")

        try:
            canonical = resolve_repository(original)

            rows, total, complete = collect_prs(
                original, canonical
            )

            new_rows = [
                row for row in rows
                if (original, row["pr_number"]) not in seen
            ]

            append_rows(PR_FILE, PR_FIELDS, new_rows)

            seen.update(
                (original, row["pr_number"])
                for row in new_rows
            )

            status = "complete" if complete else "partial"

            append_rows(REPO_FILE, REPO_FIELDS, [{
                "original_repo": original,
                "canonical_repo": canonical,
                "total_prs": total,
                "retrieved_prs": len(rows),
                "status": status,
                "error": ""
            }])

            print("Canonical name:", canonical)
            print("Total PRs:", total)
            print("Retrieved:", len(rows))
            print("New records:", len(new_rows))
            print("Status:", status)

        except (requests.RequestException, RuntimeError) as e:
            append_rows(REPO_FILE, REPO_FIELDS, [{
                "original_repo": original,
                "canonical_repo": canonical,
                "total_prs": "",
                "retrieved_prs": "",
                "status": "error",
                "error": str(e)
            }])

            print("Error:", e)

        time.sleep(3)

    print("\nCollection finished.")


if __name__ == "__main__":
    main()
