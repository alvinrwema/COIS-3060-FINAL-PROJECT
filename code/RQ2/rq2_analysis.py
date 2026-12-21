
from pathlib import Path
import json
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Project paths
ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "RQ2"
FIGURES = RESULTS / "figures"
CASE = RESULTS / "experiments" / "case_01"

FIGURES.mkdir(parents=True, exist_ok=True)

# Load datasets
repos = pd.read_csv(RESULTS / "repository_scan.csv")
prs = pd.read_csv(RESULTS / "dependabot_prs.csv")
filters = pd.read_csv(RESULTS / "pr_filter_scan.csv")
matches = pd.read_csv(RESULTS / "matched_updates.csv")
ci = pd.read_csv(RESULTS / "dependabot_ci_results.csv")
runs = pd.read_csv(
    RESULTS / "relevant_workflow_runs_expanded.csv"
)

# Restrict analysis to the primary 50 repositories
scope = repos.head(50).copy()
scope_names = scope["canonical_repo"]

prs = prs[prs["canonical_repo"].isin(scope_names)]
filters = filters[
    filters["canonical_repo"].isin(scope_names)
]
matches = matches[
    matches["canonical_repo"].isin(scope_names)
]
ci = ci[ci["canonical_repo"].isin(scope_names)]
runs = runs[runs["repository"].isin(scope_names)]

matched_prs = matches[
    ["canonical_repo", "pr_number"]
].drop_duplicates()

# Plot configuration
plt.rcParams.update({
    "font.size": 11,
    "axes.titlesize": 14,
    "axes.labelsize": 11,
    "figure.dpi": 150,
    "axes.spines.top": False,
    "axes.spines.right": False
})

BLUE = "#2563eb"
GREEN = "#16a34a"
RED = "#dc2626"
GRAY = "#9ca3af"
AMBER = "#d97706"


def save_figure(fig, filename):
    fig.tight_layout()
    fig.savefig(
        FIGURES / filename,
        dpi=300,
        bbox_inches="tight",
        facecolor="white"
    )
    plt.close(fig)
    print("Created:", filename)


def horizontal_chart(labels, values, title,
                     xlabel, filename, colors):
    fig, ax = plt.subplots(figsize=(10, 5.5))

    bars = ax.barh(labels, values, color=colors)
    ax.invert_yaxis()
    ax.bar_label(bars, padding=5)
    ax.set_xlim(0, max(values) * 1.20)
    ax.set_title(title, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", alpha=0.2)
    ax.set_axisbelow(True)

    save_figure(fig, filename)


# Figure 01: PR screening
horizontal_chart(
    [
        "Collected Dependabot PRs",
        "Priority PRs inspected",
        "Relevant matched PRs"
    ],
    [
        len(prs),
        len(filters),
        len(matched_prs)
    ],
    "Dependabot Pull Request Screening",
    "Number of pull requests",
    "01_pr_screening.png",
    [BLUE, "#60a5fa", GREEN]
)

# Figure 02: Historical head CI signals
head_order = [
    "no_evidence",
    "failure_signal",
    "success_signal",
    "mixed_or_incomplete"
]

head_counts = ci["head_signal"].value_counts().reindex(
    head_order, fill_value=0
)

horizontal_chart(
    [
        "No evidence",
        "Failure signal",
        "Success signal",
        "Mixed or incomplete"
    ],
    head_counts.tolist(),
    "Historical Dependabot Head CI Signals",
    "Number of pull requests",
    "02_dependabot_ci_signals.png",
    [GRAY, RED, GREEN, AMBER]
)

# Figure 03: Relevant workflow conclusions
run_order = ["skipped", "success", "failure"]

run_counts = runs["conclusion"].value_counts().reindex(
    run_order, fill_value=0
)

horizontal_chart(
    ["Skipped", "Success", "Failure"],
    run_counts.tolist(),
    "Relevant Historical Workflow Conclusions",
    "Number of workflow runs",
    "03_workflow_conclusions.png",
    [GRAY, GREEN, RED]
)

# Figure 04: Match types
match_order = [
    "partial_upgrade",
    "exact_major",
    "beyond_rq1_latest"
]

match_counts = matches["match_type"].value_counts().reindex(
    match_order, fill_value=0
)

horizontal_chart(
    [
        "Partial upgrade",
        "Exact major",
        "Beyond RQ1 latest"
    ],
    match_counts.tolist(),
    "Dependency Update Match Types",
    "Number of matched records",
    "04_update_match_types.png",
    [AMBER, BLUE, GREEN]
)

# Figure 05: Top ten matched actions
top_actions = matches["action"].value_counts().head(10)

horizontal_chart(
    top_actions.index.tolist(),
    top_actions.tolist(),
    "Top 10 Matched GitHub Actions",
    "Number of matched records",
    "05_top_matched_actions.png",
    BLUE
)

# Figure 06: Case 01 CI comparison
with open(
    CASE / "baseline_attempt_02.json",
    encoding="utf-8"
) as f:
    baseline = json.load(f)

with open(
    CASE / "codex_post_update_ci.json",
    encoding="utf-8"
) as f:
    codex = json.load(f)


def job_counts(data):
    return pd.Series(
        [job["conclusion"] for job in data["jobs"]]
    ).value_counts()


baseline_counts = job_counts(baseline)
codex_counts = job_counts(codex)

comparison = pd.DataFrame({
    "Baseline": [
        baseline_counts.get("success", 0),
        baseline_counts.get("failure", 0),
        baseline_counts.get("cancelled", 0)
    ],
    "Codex update": [
        codex_counts.get("success", 0),
        codex_counts.get("failure", 0),
        codex_counts.get("cancelled", 0)
    ]
}, index=["Passed", "Failed", "Canceled"]).T

fig, ax = plt.subplots(figsize=(8, 5.5))

comparison.plot(
    kind="bar",
    stacked=True,
    color=[GREEN, RED, GRAY],
    ax=ax,
    width=0.5,
    rot=0
)

for container in ax.containers:
    labels = [
        str(int(bar.get_height()))
        if bar.get_height() > 0 else ""
        for bar in container
    ]

    ax.bar_label(
        container,
        labels=labels,
        label_type="center",
        color="white",
        fontweight="bold"
    )

ax.set_title(
    "Case 01: Baseline vs. Codex CI",
    fontweight="bold"
)
ax.set_ylabel("Number of CI jobs")
ax.set_ylim(0, 16)
ax.legend(loc="upper center", ncol=3)

save_figure(fig, "06_codex_ci_comparison.png")

comparison.to_csv(
    RESULTS / "case_01_ci_comparison.csv"
)

# Export descriptive statistics
statistics = []


def add_metric(category, metric, count, denominator=None):
    statistics.append({
        "category": category,
        "metric": metric,
        "count": count,
        "denominator": denominator,
        "percentage": (
            float(f"{count / denominator * 100:.4g}")
            if denominator else None
        )
    })


add_metric("Scope", "Repositories sampled", len(scope))

for status, count in scope["status"].value_counts().items():
    add_metric("Repository scan", status, count, len(scope))

add_metric("Screening", "Collected PRs", len(prs))
add_metric(
    "Screening", "Inspected PRs",
    len(filters), len(prs)
)
add_metric(
    "Screening", "Uninspected PRs",
    len(prs) - len(filters), len(prs)
)
add_metric(
    "Screening", "Matched PRs",
    len(matched_prs), len(filters)
)
add_metric(
    "Scope", "Repositories with matches",
    matches["canonical_repo"].nunique(), len(scope)
)
add_metric("Matches", "Matched records", len(matches))

for label, count in head_counts.items():
    add_metric("Head CI", label, count, len(ci))

for label, count in ci["classification"].value_counts().items():
    add_metric("PR classification", label, count, len(ci))

for label, count in run_counts.items():
    add_metric("Workflow runs", label, count, len(runs))

for label, count in match_counts.items():
    add_metric("Match types", label, count, len(matches))

for label, count in top_actions.items():
    add_metric("Top actions", label, count, len(matches))

for condition, row in comparison.iterrows():
    for label, count in row.items():
        add_metric(
            condition, label, int(count), int(row.sum())
        )

summary = pd.DataFrame(statistics)

summary.to_csv(
    RESULTS / "rq2_summary_statistics.csv",
    index=False
)

print("\n=== RQ2 SUMMARY ===")
print(summary.to_string(index=False))
print("\nAnalysis completed successfully.")
print("Figures:", FIGURES)
