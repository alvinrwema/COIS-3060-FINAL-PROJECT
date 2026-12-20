# COIS 3060 — RQ2 preliminary materials

This folder contains preliminary RQ2 material based on the RQ1 outdated GitHub Actions dataset.

## Files
- `RQ2_case_study_tango.pptx`: three-slide preliminary case study.
- `RQ2_tango_case_study.md`: written case-study notes, evidence, interpretation, and limitations.
- `rq2_next_repositories_to_check.csv`: candidate repositories from the RQ1 dataset for further historical screening.

## Important research limitations
- The `allenai/tango` example is a case study, not a representative estimate of Dependabot effectiveness.
- The two Dependabot pull requests were opened before the RQ1 snapshot date; do not describe them as Dependabot responding after that snapshot.
- Open PR status does not establish CI failure.
- A missing PR does not establish Dependabot failure unless historical GitHub Actions configuration and observation time are verified.
- Do not report population-level detection, merge, or delay percentages until the sample and matching procedure are complete.

## Suggested next steps
1. Confirm historical Dependabot configuration at each exact workflow commit.
2. Match Dependabot PRs to the same workflow file and action.
3. Record PR creation date, merge date/status, and CI checks where evidence is available.
4. Document inclusion criteria and observation-window limits.
