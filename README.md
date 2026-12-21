# COIS 3060H Group Project

This repository contains the replication package for our study on outdated GitHub Actions dependencies in Python repositories. It includes the dataset, scripts and results used in our research.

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
├── requirements.txt      # Required Python packages
└── README.md             # Project documentation
```

## 3. Installation

### Step 1: Clone the repository

```bash
git clone https://github.com/alvinrwema/COIS-3060-PROJECT.git
cd COIS-3060-PROJECT
```

### Step 2: Install the required packages

```bash
pip install -r requirements.txt
```

### Step 3: Retrieve the dataset

Make sure Git LFS is installed, then run:

```bash
git lfs pull
```

### Step 4: Configure the GitHub token

Create a `.env` file in the main project folder and add your GitHub token:

```env
GITHUB_TOKEN=your_github_token
```

A GitHub token is required to access the GitHub API.

**Note:** Also,keep your `.env` file private and do not upload it to GitHub.

## 4. Dataset

We used the [PolyCI dataset](https://github.com/taher-ghaleb/PolyCI) and selected repositories based on the following criteria:

- Python repositories using GitHub Actions.
- At least 100 GitHub stars.
- Public repositories.
- Not archived or forked.

## 5. Usage

### RQ1 – Outdated GitHub Actions Dependencies

The script collects workflow history, identifies outdated action references, calculates major version gaps, analyses update times and compares repositories with and without Dependabot.

The analysis uses **December 31, 2025**, as the cutoff date.

To run the analysis:

```bash
python -u code/RQ1/rq_1.py
```

The results and figures are saved in:

```text
results/RQ1/
```

## 6. Results

### RQ1 Results

The [results/RQ1/](results/RQ1/) folder contains the following results and figures:

- Workflow outdatedness.
- Individual action reference outdatedness.
- Major version gaps.
- Distribution of outdated dependencies across repositories.
- Top 10 repositories with the most outdated references.
- Share of outdated references accounted for by the top 10 repositories.
- Time taken for outdated dependencies to become current.
- Comparison of repositories with and without Dependabot.

Also, this folder also contains [outdated_cases.csv](results/RQ1/outdated_cases.csv), which includes the confirmed outdated action references identified in RQ1.
