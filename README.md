COIS 3060H Group Project
This repository contains the replication package for our study on outdated GitHub Actions dependencies in Python repositories. It includes the dataset, scripts and results used in our research.
Research Questions
* RQ1: How common are outdated major versions of GitHub Actions in Python repositories, and how outdated are they?
* RQ2: How effective are AI coding agents compared to Dependabot in resolving outdated GitHub Actions dependencies in Python projects?
* RQ3: What factors contribute to GitHub Actions dependencies remaining outdated in Python repositories?
Package Structure
.
├── code/                 # Scripts used for the analysis
├── data/                 # Dataset used in the study
├── results/              # Results and figures for each research question
├── requirements.txt      # Required Python packages
└── README.md             # Project documentation
Installation
Clone the repository:
git clone https://github.com/alvinrwema/COIS-3060-PROJECT.git
cd COIS-3060-PROJECT
Install the required Python packages:
pip install -r requirements.txt
Retrieve the dataset using Git LFS:
git lfs pull
Also create a .env file in the main project folder and add your GitHub token:
GITHUB_TOKEN=your_github_token
A GitHub token is required to access the GitHub API. Also keep your .env file private and do not upload it to GitHub.
Dataset
We used the PolyCI dataset and selected repositories based on the following criteria:
* Python repositories using GitHub Actions.
* At least 100 GitHub stars.
* Public repositories.
* Not archived or forked.
Usage
RQ1 – Outdated GitHub Actions Dependencies
The script collects workflow history, identifies outdated action references, calculates major version gaps, analyses update times and compares repositories with and without Dependabot.
The analysis uses December 31, 2025, as the cutoff date.
To run RQ1:
python -u code/RQ1/rq_1.py
The results and figures are then saved in:
results/RQ1/
Results
The results/RQ1/ folder contains the following results:
* Workflow outdatedness.
* Individual action reference outdatedness.
* Major version gaps.
* Distribution of outdated dependencies across repositories.
* Top 10 repositories with the most outdated references.
* Share of outdated references accounted for by the top 10 repositories.
* Time taken for outdated dependencies to become current.
* Comparison of repositories with and without Dependabot.
Also,the folder also contains outdated_cases.csv, which includes the confirmed outdated action references identified in RQ1.
