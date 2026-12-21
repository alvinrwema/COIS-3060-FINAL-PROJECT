# RQ2 Experimental Setup Notes

## Case 01

- Repository: abetlen/llama-cpp-python
- Historical Dependabot PR: 2248
- Dependency: actions/cache
- Update: v4 to v5
- Historical baseline: d185d64aa6de50acea2e2cdfdc12bcf4a721f946
- Codex CLI: 0.179.0

## Methodological deviation

Uploading the historical snapshot unintentionally
activated Dependabot version updates.

Six new pull requests were generated.
All six were closed and excluded from the study.

The Dependabot configuration was removed in
experimental commit 64403d7.

GitHub Actions remained disabled during this incident.

No newly generated Dependabot proposal will be
used to evaluate Codex or Dependabot effectiveness.

## Baseline environment adaptation

Original baseline run: 50730016234
Result: Environmental failure.

Ubuntu 26.04 did not provide Python 3.9.

The Ubuntu runner was pinned to Ubuntu 24.04
for both baseline and Codex testing conditions.

No Python versions, tests or target dependency
versions were changed.
