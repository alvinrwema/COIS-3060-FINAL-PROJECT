# RQ2 preliminary historical case study: allenai/tango

## Purpose
This case study illustrates how the RQ1 dataset can be linked to historical Dependabot pull requests. It distinguishes dependency detection/proposal from successful resolution.

## RQ1 dataset observation
The RQ1 CSV contains 11 outdated-action records for `allenai/tango`, all associated with `.github/workflows/main.yml` at snapshot commit `6aaa8ff0f20387c51dcdf4ab0718787eb55ea794`, reference date 2024-05-30 17:33:29 UTC.

The relevant action/version observations include:
- `actions/checkout@v3`; latest release recorded by RQ1 at the snapshot: `v4.1.6` (released 2024-05-16).
- `actions/setup-python@v4`; latest release recorded: `v5.1.0` (released 2024-03-26).
- `actions/cache@v3`; latest release recorded: `v4.0.2` (released 2024-03-19).
- `actions/upload-artifact@v3`; latest release recorded: `v4.3.3` (released 2024-04-22).

## Dependabot PR evidence
The repository's pull-request listing shows Dependabot GitHub Actions PRs opened on 2024-04-05:
- [PR #617 — Bump actions/checkout from 3 to 4](https://github.com/allenai/tango/pull/617). The PR page identifies `dependabot[bot]` as author, labels it `github_actions`, and shows it as open. The files-changed view confirms edits to `.github/workflows/main.yml` (as well as other workflow files), replacing `actions/checkout@v3` with `@v4`.
- [PR #614 — Bump actions/setup-python from 4 to 5](https://github.com/allenai/tango/pull/614). The PR page identifies `dependabot[bot]` as author, labels it `github_actions`, and shows it as open. The files-changed view confirms edits to `.github/workflows/main.yml`, replacing `actions/setup-python@v4` with `@v5`.

The PR pages show the Dependabot-created commits dated 2024-04-05 and additional branch-update commits dated 2024-05-30. At the time of inspection, both PRs were still marked Open.

## Preliminary interpretation
This is evidence of **detection and proposal**: Dependabot recognized outdated GitHub Actions and opened PRs targeting the affected workflow. It is not evidence of successful resolution: the inspected PR pages remained open, so a merge was not observed.

For `actions/checkout`, RQ1 records the newer `v4.1.6` release as available by the 2024-05-30 snapshot, whereas PR #617 proposed the v4 major line. This means the PR did not necessarily encode the newest patch release at the later snapshot; version-policy details and PR branch updates should be examined before calling it delayed or stale.

## Limitations
- One repository is a case study, not a representative sample.
- Open PR status is not evidence of a failed CI run.
- The PRs were opened before the RQ1 snapshot date; they demonstrate that Dependabot had already proposed updates, not a new response after that snapshot.
- The RQ1 dataset records workflow snapshots, not a full event history of every dependency reference. Matching should be performed at the workflow-file/action level.
- A historical Dependabot configuration file should still be inspected at the exact commit if configuration eligibility is part of the formal sampling rule. The existence of these GitHub Actions-labeled Dependabot PRs is direct evidence that Dependabot did create action-update proposals in this repository.

## Sources
- RQ1 `outdated_cases(2).csv`, rows for `allenai/tango` (11 records).
- https://github.com/allenai/tango/pulls
- https://github.com/allenai/tango/pull/617
- https://github.com/allenai/tango/pull/617/files
- https://github.com/allenai/tango/pull/614
- https://github.com/allenai/tango/pull/614/files

## Next step
Repeat the same workflow/action-level matching for more repositories from the RQ1 dataset, then calculate detection, merge, and delay measures only over eligible cases with a sufficient observation window.
