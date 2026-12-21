# RQ2: Comparative Effectiveness of Codex and Dependabot

## 1. Research Question

How effective are AI coding agents compared to Dependabot in resolving outdated GitHub Actions dependencies in Python projects?

## 2. Methodology

An exploratory sample of 50 repositories was selected from the outdated GitHub Actions dependency dataset produced in RQ1. Historical Dependabot pull requests were retrieved using the GitHub API.

Priority candidates were identified using pull request titles and subsequently inspected for major-version GitHub Actions dependency updates corresponding to dependencies identified in RQ1.

Historical CI evidence was collected from pull request head commits and, where applicable, merge commits. Pull request closure or non-merging was not independently considered evidence of technical failure.

Codex was evaluated using an isolated reconstruction of a historical repository state preceding a Dependabot update. The agent was instructed to perform the same dependency version update while preserving workflow functionality and test coverage.

## 3. Historical Dependabot Results

A total of 6,254 Dependabot pull requests were collected within the primary repository sample. Of these, 451 priority candidates were inspected, yielding 105 relevant pull requests and 339 matched dependency records across 11 repositories.

Among the 105 relevant pull requests:

- 68 (64.76%) had no retrievable head CI evidence.
- 24 (22.86%) exhibited failure signals.
- 7 (6.667%) exhibited success signals.
- 6 (5.714%) exhibited mixed or incomplete signals.

These signals do not independently establish whether a dependency update was technically successful. Consequently, all 105 pull requests retained inconclusive final classifications.

Analysis of 65 relevant historical workflow runs identified 18 successful runs, 13 failed runs and 34 skipped runs.

Among the 31 runs with success or failure conclusions, 58.06% succeeded. This represents a workflow-level statistic rather than an overall Dependabot success rate.

## 4. Dependency Update Patterns

Of the 339 matched dependency records:

- 142 (41.89%) represented partial upgrades.
- 132 (38.94%) represented exact major-version matches.
- 65 (19.17%) represented upgrades beyond the latest version recorded in RQ1.

The most frequently matched dependency was actions/checkout, accounting for 182 records (53.69%), followed by actions/setup-python with 55 records (16.22%).

## 5. Codex Experimental Evaluation

The completed experimental case involved the abetlen/llama-cpp-python repository and historical Dependabot pull request #2248, which updated actions/cache from v4 to v5.

The reconstructed baseline initially encountered runner compatibility problems. After pinning Ubuntu runners to Ubuntu 24.04, all 14 baseline CI jobs passed.

Two initial Codex attempts were blocked by sandbox configuration issues. The third attempt successfully updated all five dependency references within 25 seconds, modifying one workflow file without removing or disabling tests.

Post-update CI produced the following results:

| Outcome | Baseline | Codex |
|---|---:|---:|
| Successful jobs | 14 | 10 |
| Failed jobs | 0 | 1 |
| Canceled jobs | 0 | 3 |
| Total jobs | 14 | 14 |

The Linux Python 3.9 job experienced a runtime abort during model initialization. Three additional Linux jobs were canceled, consistent with matrix fail-fast behavior.

Although the updated cache action successfully restored the model cache, full functional validation was not achieved. The underlying runtime failure could not conclusively be attributed to the dependency update.

## 6. Discussion

The findings demonstrate that Codex can perform targeted major-version GitHub Actions dependency updates while preserving existing workflow structure and test coverage.

However, successful code modification does not necessarily guarantee successful functional validation.

Historical Dependabot evidence was frequently unavailable, incomplete or potentially affected by unrelated failures. These limitations complicate the establishment of reliable comparative success rates.

The selected historical Dependabot workflow run for Case 01 passed all 14 jobs, whereas the reconstructed Codex-updated workflow did not pass completely. Nevertheless, differences between historical and reconstructed execution environments and conflicting historical CI signals prevent a definitive comparative judgment.

## 7. Threats to Validity

- The repository sample was prioritized rather than randomly selected.
- Only 50 repositories were included in the primary analysis.
- One repository had incomplete pull request collection because of GitHub search limitations.
- A total of 5,803 collected pull requests were not inspected.
- Title-based candidate filtering may have excluded relevant dependency updates.
- Historical CI evidence was frequently unavailable.
- Repeated dependency proposals and multiple workflow records may not represent independent observations.
- Only one of the five planned Codex experimental cases was executed.
- Historical and reconstructed CI environments differed.
- Cache state differed between experimental runs.
- The Codex editing time excludes infrastructure-blocked attempts and CI execution time.
- The underlying cause of the observed runtime failure remains undetermined.

## 8. Conclusion

The exploratory results establish that Codex can correctly implement a targeted GitHub Actions major-version dependency update without removing existing tests.

However, the available evidence is insufficient to establish whether Codex is more or less effective than Dependabot overall.

Additional paired experiments, controlled execution environments and more complete historical CI evidence are required to establish reliable comparative effectiveness estimates.

The results should therefore be interpreted as preliminary exploratory findings rather than definitive evidence of superiority for either approach.
