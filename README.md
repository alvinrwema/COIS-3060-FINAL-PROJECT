# COIS 3060H Group Project

Replication package 
## 1. Research Questions

- **RQ1:** How common are outdated major versions of GitHub Actions in Python repositories, and how outdated are they?
- **RQ2:** How effective are AI coding agents compared to Dependabot in resolving outdated GitHub Actions dependencies in Python projects?
- **RQ3:** What factors contribute to GitHub Actions dependencies remaining outdated in Python repositories?

## 2. Package Structure

```text
.
├── code/                 # Scripts used for the analysis
├── data/                 # Dataset used in the study
├── results/              # Results and figures
├── requirements.txt     # Required Python packages
└── README.md            # the documentation
```

## 3. Installation

### Step 1: Clone the repository

```bash
git clone https://github.com/alvinrwema/COIS-3060-FINAL-PROJECT.git
cd COIS-3060-FINAL-PROJECT
```

### Step 2: Install the required packages

```bash
pip install -r requirements.txt
```

### Step 3: Retrieve the dataset

also make sure Git LFS is installed, then run:

```bash
git lfs pull
```

### Step 4: Configure the GitHub token

Create a `.env` file in the main project folder and add your GitHub token:

```env
GITHUB_TOKEN=your_github_token
```

Also GitHub token is also required to access the GitHub API,another thing make sure the env file is private.

## 4. Dataset

We used the [PolyCI dataset](https://github.com/taher-ghaleb/PolyCI) and selected repositories based on the following criteria:

- Python repositories using GitHub Actions.
- At least 100 GitHub stars.
- Public repositories.
- Not archived or forked.

We also use the results from RQ1 for RQ2 and RQ3.

## 5. Usage

### RQ1 – Outdated GitHub Actions Dependencies

The script collects workflow history, identifies outdated action references, calculates major version gaps, analyses update times and compares repositories with and without Dependabot.


To run the analysis just do this :

```bash
python -u code/RQ1/rq_1.py
```

The results and figures are then saved in `results/RQ1/`.

### RQ2

For RQ2, we use the outdated dependencies identified in RQ1 to collect relevant Dependabot pull requests and check their CI results.

Run the following scripts in order:

```bash
python -u code/RQ2/rq2_collect.py
python -u code/RQ2/rq2_filter.py
python -u code/RQ2/rq2_ci.py
python -u code/RQ2/rq2_analysis.py
```

We also conducted a separate experiment using Codex to perform a dependency update previously proposed by Dependabot.

The experimental setup, results and figures are included in `results/RQ2/`.

### RQ3 – Factors Contributing to Outdated Dependencies

For RQ3, we use the outdated repositories identified in RQ1 to check whether they have Dependabot configured, whether Dependabot pull requests are merged and how actively the repositories are maintained.

Also make sure to configure your GitHub token locally at the top of the RQ3 script before running the analysis.

To run the analysis just do this :

```bash
python -u code/RQ3/rq3.py
```

also the results and figures are saved in `results/RQ3/`.

## 6. Results

### the RQ1 Results

The [results/RQ1/](results/RQ1/) folder contains the following results 

- Workflow outdatedness.
- Individual action reference outdatedness.
- Major version gaps.
- Distribution of outdated dependencies across repositories.
- the top 10 repositories with the most outdated references.
- Share of outdated references accounted for by the top 10 repositories.
- Time taken for outdated dependencies to become current.
- Comparison of repositories with and without Dependabot.

The folder also contains [outdated_cases.csv](results/RQ1/outdated_cases.csv), which has the outdated action references found in RQ1.

### RQ2 Results

The [results/RQ2/](results/RQ2/) folder has these results and figures:

- Dependabot pull request screening.
- Matched GitHub Actions dependency updates.
- Historical Dependabot CI results.
- Comparison of CI results before and after the Codex update.

The folder also contains the documentation and files we used for the Codex experiment

### RQ3 Results

The [results/RQ3/](results/RQ3/) folder contains these results

- Repositories with and without Dependabot configured.
- Repositories with Dependabot enabled for GitHub Actions.
- Repository activity based on the most recent commit.
- Comparison of repository activity with and without Dependabot.
- Dependabot pull request outcomes.
