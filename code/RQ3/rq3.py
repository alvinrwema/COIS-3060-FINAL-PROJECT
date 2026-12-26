import numpy as np
from matplotlib import pyplot as plt
import io
import base64
import pandas as pd
import os
from datetime import datetime, timedelta, timezone
from collections import Counter
import requests
import base64
import yaml
import json

GITHUB_TOKEN = ""
HEADERS = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
CUTOFF_DATE = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

# Read the csv with the rq1 results, extract each unique repo key & save it to a file
def get_repo_keys():
  df_comments = pd.read_csv("results/RQ1/outdated_cases.csv")
  repo_keys = dict()

  for row in df_comments.itertuples():
    repo_keys[row[1]] = repo_keys.get(row[1], True)

  print("Number of repos: ", len(repo_keys))

  with open("results/RQ3/repo_keys.json", "w", encoding="utf-8") as file:
      json.dump(repo_keys, file, indent=4)


def get_candidate_dpBot_repos():
  # dependabot_GHA_repos = []
  # dependabot_repos = []
  candidate_dpBot_repos = dict()

  with open("results/RQ3/repo_keys.json", "r", encoding="utf-8") as file:
      repo_keys = json.load(file)

  i = 0
  for k in repo_keys.keys():
    if i % 25 == 0:
      print(f"{i} repos processed")
    i += 1

    # fetches the dependabot.yml or dependabot.yaml files if they exist
    for filetype in {"yml", "yaml"}:
      resp = requests.get(f"https://api.github.com/repos/{k}/contents/.github/dependabot.{filetype}", headers=HEADERS)
      
      if resp.status_code == 200:
        # 1st field of the dict value is filename, 2nd is whether the candidate repo has GHA configured
        candidate_dpBot_repos[k] = ["dependabot."+filetype, False]

        # get the contents of the yml file
        try:
          raw_yaml = base64.b64decode(resp.json()["content"]).decode("utf-8")
          config = yaml.safe_load(raw_yaml) or {}
          updates = config.get("updates") or []
        except yaml.YAMLError as exc:
          print("yaml loading error encountered")
        
        # check to see if dependabot is configured to check for GHA
        for entry in updates:
          if isinstance(entry, dict) and entry.get("package-ecosystem") == "github-actions":
            candidate_dpBot_repos[k] = ["dependabot."+filetype, True]
            break
        break

  # save the dicts to files
  # with open("results/RQ3/dpBot_GHA_repo_keys.json", "w", encoding="utf-8") as file:
  #       json.dump(dependabot_GHA_repos, file, indent=4)
  # with open("results/RQ3/dpBot_repo_keys.json", "w", encoding="utf-8") as file:
  #       json.dump(dependabot_repos, file, indent=4)
  with open("results/RQ3/candidate_dpBot_repo_keys.json", "w", encoding="utf-8") as file:
        json.dump(candidate_dpBot_repos, file, indent=4)

  print("Possibly has dependabot enabled", len(candidate_dpBot_repos))
  # print("Has GHA enabled for dependabot", len(dependabot_GHA_repos))
  # print("Has dependabot configured", len(dependabot_repos))
  # print("Doesn't have dependabot configured", len(non_dependabot_repos))


def check_dpBot_repo_candidates():
  with open("results/RQ3/candidate_dpBot_repo_keys.json", "r", encoding="utf-8") as file:
      candidate_repos = json.load(file)

  dependabot_GHA_repos = []
  dependabot_repos = []
  no_dependabot_repos = []

  i = 0
  # the following code was primarly generated using google's gemeni summary
  for k in candidate_repos.keys():
    if i % 25 == 0:
      print(f"{i} repos processed")
    i += 1

    url = f"https://api.github.com/repos/{k}/commits"
    params = {"path": "/.github/"+candidate_repos[k][0], "per_page": 100}
    commits = []
    while url:
        response = requests.get(url, headers=HEADERS, params=params)
        if response.status_code == 200:
          commits.extend(response.json())
          
          # Follow pagination to reach the oldest commit
          url = response.links.get("next", {}).get("url")
          params = {}  # Params are already included in the 'next' URL

    if commits:
        # The last item in the list is the oldest commit
        first_commit = commits[-1]
        creation_date = first_commit["commit"]["author"]["date"]

        # is an eligable candidate if the creaton date of the config file is older than the CUTOFF date
        if CUTOFF_DATE > datetime.strptime(creation_date, "%Y-%m-%dT%H:%M:%S%z"):
          if candidate_repos[k][1] == True:
            dependabot_GHA_repos.append(k)
          dependabot_repos.append(k)

  # get all the repos that dont have dependabot enabled as of the cutoff date
  with open("results/RQ3/repo_keys.json", "r", encoding="utf-8") as file:
      repo_keys = json.load(file)
  for k in repo_keys:
     if k not in dependabot_GHA_repos and k not in dependabot_repos:
        no_dependabot_repos.append(k)

  # save them to files 
  with open("results/RQ3/dpBot_GHA_repo_keys.json", "w", encoding="utf-8") as file:
      json.dump(dependabot_GHA_repos, file, indent=4)
  with open("results/RQ3/dpBot_repo_keys.json", "w", encoding="utf-8") as file:
      json.dump(dependabot_repos, file, indent=4)
  with open("results/RQ3/no_dpBot_repo_keys.json", "w", encoding="utf-8") as file:
        json.dump(no_dependabot_repos, file, indent=4)


# gets all prs made by dependabot for each repo
def get_dpBot_prs():
  # stores frequencies of open, merged, and unmerbed & closed prs for a given repo
  open_prs = dict()
  merged_prs = dict()
  closed_prs = dict()

  with open("results/RQ3/dpBot_GHA_repo_keys.json", "r", encoding="utf-8") as file:
      dependabot_GHA_repos = json.load(file)

  i = 0
  for r in dependabot_GHA_repos:
    if i % 10 == 0:
      print(f"{i} repos processed")
    i += 1

    params = { "state": "all", "per_page": 100, "page": 1}
    open_prs[r] = 0
    closed_prs[r] = 0
    merged_prs[r] = 0

    response = requests.get(f"https://api.github.com/repos/{r}/pulls", headers=HEADERS, params=params, timeout=15)
    if response.status_code == 200:
      prs = response.json()
      
      # check each PR
      for pr in prs:
        # only checks PRs by dependabot, counts how many open, merged, & closed without merging prs
        if pr['user']['login'] == "dependabot[bot]":
            
            if pr["state"] == "open":
              # checks if the PR was made after the cutoff date
              if CUTOFF_DATE > datetime.strptime(pr["created_at"], "%Y-%m-%dT%H:%M:%S%z") and check_is_dep_update_pr(r, pr):
                open_prs[r] += 1
            elif pr["state"] == "closed":
              if pr.get("merged_at") is None:
                # checks if the PR was made after the cutoff date
                if CUTOFF_DATE > datetime.strptime(pr.get("closed_at"), "%Y-%m-%dT%H:%M:%S%z") and check_is_dep_update_pr(r, pr):
                  closed_prs[r] += 1
              else:
                # checks if the PR was made after the cutoff date
                if CUTOFF_DATE > datetime.strptime(pr.get("merged_at"), "%Y-%m-%dT%H:%M:%S%z") and check_is_dep_update_pr(r, pr):
                  merged_prs[r] += 1

  # save results to a file
  with open("results/RQ3/repo_dpBot_prs.json", "w", encoding="utf-8") as file:
    json.dump([open_prs, closed_prs, merged_prs], file, indent=4)

# check that a given pr was a dependency update pr
def check_is_dep_update_pr(r, pr):
  # this chunk of code was generated by google search gemeni summary & slightly modified
  files_resp = requests.get(f"https://api.github.com/repos/{r}/pulls/{pr['number']}/files", headers=HEADERS)
  files_resp.raise_for_status()
  files = files_resp.json()
  for file in files:
      filename = file.get("filename", "")
      # Dependabot updates workflows in .github/workflows/ or composite action files
      is_workflow = filename.startswith(".github/workflows/") and filename.endswith((".yml", ".yaml"))
      is_composite_action = filename.endswith(("action.yml", "action.yaml"))
      if is_workflow or is_composite_action:
        return True
  return False


# gets the number of days since a repo's last commit for each repo
def get_days_since_last_commit():
  repo_last_update = dict()

  with open("results/RQ3/repo_keys.json", "r", encoding="utf-8") as file:
      repo_keys = json.load(file)

  i = 0
  for k in repo_keys.keys():
    if i % 25 == 0:
      print(f"{i} repos processed")
    i += 1
    
    # get the last commit date for the repo if its not after the cutoff date
    resp = requests.get(f"https://api.github.com/repos/{k}/commits", headers=HEADERS, params = {"until": CUTOFF_DATE, "per_page": 1})
    if resp.status_code == 200:
      diff = CUTOFF_DATE - datetime.strptime(resp.json()[0]["commit"]["author"]["date"], "%Y-%m-%dT%H:%M:%S%z")
      repo_last_update[k] = diff.days
  
  # save results to a file
  with open("results/RQ3/repo_days_since_last_commit.json", "w", encoding="utf-8") as file:
    json.dump(repo_last_update, file, indent=4)


def make_figures_and_results():
  with open("results/RQ3/repo_days_since_last_commit.json", "r", encoding="utf-8") as file:
      repo_last_update = json.load(file)
  with open("results/RQ3/no_dpBot_repo_keys.json", "r", encoding="utf-8") as file:
      non_dpBot_repos = json.load(file)
  with open("results/RQ3/dpBot_repo_keys.json", "r", encoding="utf-8") as file:
      dpBot_repos = json.load(file)
  with open("results/RQ3/dpBot_GHA_repo_keys.json", "r", encoding="utf-8") as file:
      dpBot_GHA_repos = json.load(file)
  with open("results/RQ3/repo_dpBot_prs.json", "r", encoding="utf-8") as file:
        open_prs, closed_prs, merged_prs = json.load(file)

  # makes the days since last commit bar chart
  i = 0
  bins = dict()
  for d in repo_last_update.values():
    bins[d // 90] = bins.get(d // 90, 0) + 1
    i += 1
  plt.bar(bins.keys(), bins.values())
  plt.xlabel('Number of 3 month periods')
  plt.ylabel('Number of repos')
  plt.title('Days since last commit for all outdated repos')
  plt.grid(axis='y')
  plt.text(x=0, y=bins[0] + 5, s=f'{bins[0]}', ha='center')
  plt.savefig("results/RQ3/repo_days_since_commit.png", dpi=300, bbox_inches="tight")
  plt.close()

  # makes the days since last commit bar chart for repos without dpBot
  non_dpBot_repo_ages = dict()
  for k in non_dpBot_repos:
     if k not in dpBot_repos:
      non_dpBot_repo_ages[k] = repo_last_update[k]
  bins = dict()
  bins.clear()
  i = 0
  for d in non_dpBot_repo_ages.values():
    bins[d // 90] = bins.get(d // 90, 0) + 1
    i += 1
  plt.bar(bins.keys(), bins.values())
  plt.xlabel('Number of 3 month periods')
  plt.ylabel('Number of repos')
  plt.title('Days since last commit for repos without Dependabot configured')
  plt.grid(axis='y')
  plt.text(x=0, y=bins[0] + 3, s=f'{bins[0]}', ha='center')
  plt.savefig("results/RQ3/repo_days_since_commit_no_dpBot.png", dpi=300, bbox_inches="tight")
  plt.close()

  # makes the days since last commit bar chart for repos with dpBot
  dpBot_repo_ages = dict()
  for k in dpBot_repos:
      dpBot_repo_ages[k] = repo_last_update[k]
  bins.clear()
  i = 0
  for d in dpBot_repo_ages.values():
    bins[d // 90] = bins.get(d // 90, 0) + 1
    i += 1
  plt.bar(bins.keys(), bins.values())
  plt.xlabel('Number of 3 month periods')
  plt.ylabel('Number of repos')
  plt.title('Days since last commit for repos with Dependabot configured')
  plt.grid(axis='y')
  plt.text(x=0, y=bins[0] + 1, s=f'{bins[0]}', ha='center')
  plt.savefig("results/RQ3/repo_days_since_commit_dpBot.png", dpi=300, bbox_inches="tight")
  plt.close()


  # get PR merge rates & PR sums
  pr_merge_rates = dict()
  pr_sums = dict()
  for k in dpBot_repos:
    if k in merged_prs and (merged_prs[k] != 0 or closed_prs[k] != 0):
      pr_merge_rates[k] = merged_prs[k] / (closed_prs.get(k, 0) + merged_prs.get(k, 0))
      pr_sums[k] = open_prs.get(k, 0) + closed_prs.get(k, 0) + merged_prs.get(k, 0)

  # merge rates boxplot
  boxplot = plt.boxplot(pr_merge_rates.values(), showmeans=True, meanline=True)
  med = boxplot['medians'][0].get_ydata()[0]
  mean = boxplot['means'][0].get_ydata()[0]
  plt.text(1.1, med, f'Median: {med:.2f}', va='center')
  plt.text(1.1, mean, f'Mean: {mean:.2f}', va='center')
  plt.title("PR merged to closed ratio for repos with closed Dependabot PRs")
  plt.ylabel("Merged to closed ratio")
  plt.savefig("results/RQ3/pr_marge_rates_boxplot.png", dpi=300, bbox_inches="tight")
  plt.close()

  # PR sums boxplot
  boxplot = plt.boxplot(pr_sums.values(), showmeans=True, meanline=True)
  med = boxplot['medians'][0].get_ydata()[0]
  mean = boxplot['means'][0].get_ydata()[0]
  plt.text(1.1, med, f'Median: {med:.2f}', va='center')
  plt.text(1.1, mean, f'Mean: {mean:.2f}', va='center')
  plt.title("PR sums for repos with closed Dependabot PRs")
  plt.ylabel("Number of PRs")
  plt.savefig("results/RQ3/pr_sums_boxplot.png", dpi=300, bbox_inches="tight")
  plt.close()

  # open PRs boxplot
  boxplot = plt.boxplot(open_prs.values(), showmeans=True, meanline=True)
  med = boxplot['medians'][0].get_ydata()[0]
  mean = boxplot['means'][0].get_ydata()[0]
  plt.text(1.1, med, f'Median: {med:.2f}', va='center')
  plt.text(1.1, mean, f'Mean: {mean:.2f}', va='center')
  plt.title("Open PRs boxplot")
  plt.ylabel("Number of PRs")
  plt.savefig("results/RQ3/pr_open_boxplot.png", dpi=300, bbox_inches="tight")
  plt.close()

  # closed PRs boxplot
  boxplot = plt.boxplot(closed_prs.values(), showmeans=True, meanline=True)
  med = boxplot['medians'][0].get_ydata()[0]
  mean = boxplot['means'][0].get_ydata()[0]
  plt.text(1.1, med, f'Median: {med:.2f}', va='center')
  plt.text(1.1, mean, f'Mean: {mean:.2f}', va='center')
  plt.title("Closed & unmerged PRs boxplot")
  plt.ylabel("Number of PRs")
  plt.savefig("results/RQ3/pr_closed_boxplot.png", dpi=300, bbox_inches="tight")
  plt.close()

  # merged PRs boxplot
  boxplot = plt.boxplot(merged_prs.values(), showmeans=True, meanline=True)
  med = boxplot['medians'][0].get_ydata()[0]
  mean = boxplot['means'][0].get_ydata()[0]
  plt.text(1.1, med, f'Median: {med:.2f}', va='center')
  plt.text(1.1, mean, f'Mean: {mean:.2f}', va='center')
  plt.title("Merged PRs boxplot")
  plt.ylabel("Number of PRs")
  plt.savefig("results/RQ3/pr_merged_boxplot.png", dpi=300, bbox_inches="tight")
  plt.close()


  # DpBot config statuses figure
  plt.bar(["GHA enabled DpBot", "Has Dependabot", "No Dependabot"],
    [len(dpBot_GHA_repos), len(dpBot_repos), len(non_dpBot_repos)])
  plt.ylabel('Number of repos')
  plt.title("Repo dependabot GHA status")
  plt.grid(axis='y')
  plt.text(x=0, y=len(dpBot_GHA_repos) + 5, s=f'{len(dpBot_GHA_repos)}', ha='center')
  plt.text(x=1, y=len(dpBot_repos) + 5, s=f'{len(dpBot_repos)}', ha='center')
  plt.text(x=2, y=len(non_dpBot_repos) + 5, s=f'{len(non_dpBot_repos)}', ha='center')
  plt.savefig("results/RQ3/repo_dp_statuses.png", dpi=300, bbox_inches="tight")
  plt.close()


print("Start of program")
# get the repo key of each repo with outdated actions from RQ1
# get_repo_keys()
# # get all repos that have dependabot config files
# get_candidate_dpBot_repos()
# # filter out any repos whose dependabot config files are younger than the cutoff date
# check_dpBot_repo_candidates()
# # get all dependency update prs made by dependabot & categorize them based on whether they're open or closed & merged or not
# get_dpBot_prs()
# # get the number of days since the latest commite before the cutoff date
# get_days_since_last_commit()
# makes all the figures used by the resulsts & some stats pertaining to PRs are printed
make_figures_and_results()