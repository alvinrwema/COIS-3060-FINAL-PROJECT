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

# Read the csv with the rq1 results, extract each unique repo key & save it to a file
def get_repo_keys():
  df_comments = pd.read_csv("results/RQ1/outdated_cases.csv")
  repo_keys = dict()

  for row in df_comments.itertuples():
    repo_keys[row[1]] = repo_keys.get(row[1], True)

  print("Number of repos: ", len(repo_keys))

  with open("results/RQ3/repo_keys.json", "w", encoding="utf-8") as file:
      json.dump(repo_keys, file, indent=4)


def get_repo_dpBot_statuses():
  dependabot_GHA_repos = []
  dependabot_repos = []
  non_dependabot_repos = []
  has_ignore_tag_repos = []

  with open("results/RQ3/repo_keys.json", "r", encoding="utf-8") as file:
      repo_keys = json.load(file)

  i = 0
  for k in repo_keys.keys():
    if i % 25 == 0:
      print(f"{i} repos processed")
    i += 1

    has_dp_bot = False
    # fetches the dependabot.yml or dependabot.yaml files if they exist
    for filetype in {"yml", "yaml"}:
      resp = requests.get(f"https://api.github.com/repos/{k}/contents/.github/dependabot.{filetype}", headers=HEADERS)
      
      if resp.status_code == 200:
        dependabot_repos.append(k)
        has_dp_bot = True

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

            # checks to see if dependabot is configured to ignore any dependencies
            if isinstance(entry, dict) and entry.get("ignore"):
              has_ignore_tag_repos.append(k)
              # print(bool(entry.get("ignore")))
              # print(entry)
            
            dependabot_GHA_repos.append(k)
            break
        
        break
      elif filetype == "yaml" and has_dp_bot == False:
        non_dependabot_repos.append(k)

  # save the dicts to files
  with open("results/RQ3/dpBot_GHA_repo_keys.json", "w", encoding="utf-8") as file:
        json.dump(dependabot_GHA_repos, file, indent=4)
  with open("results/RQ3/dpBot_repo_keys.json", "w", encoding="utf-8") as file:
        json.dump(dependabot_repos, file, indent=4)
  with open("results/RQ3/no_dpBot_repo_keys.json", "w", encoding="utf-8") as file:
        json.dump(non_dependabot_repos, file, indent=4)

  print("Has GHA enabled for dependabot", len(dependabot_GHA_repos))
  print("Has dependabot configured", len(dependabot_repos))
  print("Doesn't have dependabot configured", len(non_dependabot_repos))
  print("Has an ignore list", len(has_ignore_tag_repos))


# gets all prs made by dependabot for each repo
def get_dpBot_prs():
  # stores frequencies of open, merged, and unmerbed & closed prs for a given repo
  open_prs = dict()
  merged_prs = dict()
  closed_prs = dict()

  # print("open | merged | closed")

  with open("results/RQ3/dpBot_GHA_repo_keys.json", "r", encoding="utf-8") as file:
      dependabot_GHA_repos = json.load(file)

  i = 0
  for r in dependabot_GHA_repos:
    if i % 25 == 0:
      print(f"{i} repos processed")
    i += 1
    
    # print("===", r, "===")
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
            open_prs[r] += 1
          elif pr["state"] == "closed":
            if pr.get("merged_at") is None:
              closed_prs[r] += 1
            else:
              merged_prs[r] += 1
          
      # print(open_prs[r], closed_prs[r], merged_prs[r])

      # save results to a file
      with open("results/RQ3/repo_dpBot_prs.json", "w", encoding="utf-8") as file:
        json.dump([open_prs, closed_prs, merged_prs], file, indent=4)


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
    
    # get the last commit date for the repo
    resp = requests.get(f"https://api.github.com/repos/{k}/commits", headers=HEADERS, params = {"per_page": 1})
    if resp.status_code == 200:
      repo_last_update[k] = (datetime.now(timezone.utc) - datetime.strptime(resp.json()[0]["commit"]["author"]["date"], "%Y-%m-%dT%H:%M:%S%z")).days

  # save results to a file
  with open("results/RQ3/repo_days_since_last_commit.json", "w", encoding="utf-8") as file:
    json.dump(repo_last_update, file, indent=4)


def make_figs():
  with open("results/RQ3/repo_days_since_last_commit.json", "r", encoding="utf-8") as file:
    repo_last_update = json.load(file)

  # sorted_pairs = sorted(zip(repo_last_update.values(), repo_last_update.keys()))
  # sorted_values, sorted_labels = zip(*sorted_pairs)

  i = 0
  bins = dict()
  for d in repo_last_update.values():
    bins[d // 90] = bins.get(d // 90, 0) + 1
    i += 1
    # labels[d // 182.5] = (d // 182.5) * 0.5
  print(i)

  # for b in bins.keys():
  #   print(b, bins[b])

  # makes a bar chart
  # plt.plot(sorted_labels, sorted_values)
  plt.bar(bins.keys(), bins.values())
  # plt.bar(sorted_labels, sorted_values, log = True)
  plt.xlabel('Number of 3 month periods')
  plt.ylabel('Number of repos')
  plt.title('Days since last commit for all outdated repos')
  plt.grid(axis='y')
  # plt.xticks(np.arange(0, 701, 50))
  # plt.tick_params(labelbottom=False)
  plt.savefig("results/RQ3/repo_days_since_commit.png", dpi=300, bbox_inches="tight")
  # plt.show()
  plt.close()



  with open("results/RQ3/no_dpBot_repo_keys.json", "r", encoding="utf-8") as file:
      non_dpBot_repos = json.load(file)
  with open("results/RQ3/dpBot_repo_keys.json", "r", encoding="utf-8") as file:
      dpBot_repos = json.load(file)
  with open("results/RQ3/dpBot_GHA_repo_keys.json", "r", encoding="utf-8") as file:
      dpBot_GHA_repos = json.load(file)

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
  print(i)

  for b in bins.keys():
    print(b, bins[b])

  # makes a bar chart
  plt.bar(bins.keys(), bins.values())
  plt.xlabel('Number of 3 month periods')
  plt.ylabel('Number of repos')
  plt.title('Days since last commit for repos without Dependabot configured')
  plt.grid(axis='y')
  plt.savefig("results/RQ3/repo_days_since_commit_no_dpBot.png", dpi=300, bbox_inches="tight")
  plt.close()

  dpBot_repo_ages = dict()
  for k in non_dpBot_repos:
     if k in dpBot_repos:
      dpBot_repo_ages[k] = repo_last_update[k]

  bins = dict()
  bins.clear()
  i = 0
  for d in dpBot_repo_ages.values():
    bins[d // 90] = bins.get(d // 90, 0) + 1
    i += 1
  print(i)

  # for b in bins.keys():
  #   print(b, bins[b])

  # makes a bar chart
  plt.bar(bins.keys(), bins.values())
  plt.xlabel('Number of 3 month periods')
  plt.ylabel('Number of repos')
  plt.title('Days since last commit for repos with Dependabot configured')
  plt.grid(axis='y')
  plt.savefig("results/RQ3/repo_days_since_commit_dpBot.png", dpi=300, bbox_inches="tight")
  plt.close()


  # PRs graphs
  with open("results/RQ3/repo_dpBot_prs.json", "r", encoding="utf-8") as file:
      open_prs, closed_prs, merged_prs = json.load(file)


  pr_merge_rates = dict()
  for k in dpBot_repos:
     if k in merged_prs and merged_prs[k] != 0 and closed_prs[k] != 0:
      pr_merge_rates[k] = merged_prs[k] / (closed_prs[k] + merged_prs[k])

  print("pr merge rate:", sum(pr_merge_rates.values()) / len(pr_merge_rates.values()))

  pr_merge_rates = dict()
  pr_merge_rates.clear()
  for k in dpBot_GHA_repos:
    if k in merged_prs and merged_prs[k] != 0 and closed_prs[k] != 0:
      pr_merge_rates[k] = merged_prs[k] / (closed_prs[k] + merged_prs[k])

  print("pr merge rate with GHA:", sum(pr_merge_rates.values()) / len(pr_merge_rates.values()))


  print("open avg", sum(open_prs.values()) / len(open_prs.values()))
  print("closed no merge avg", sum(closed_prs.values()) / len(closed_prs.values()))
  print("merged avg", sum(merged_prs.values()) / len(merged_prs.values()))

  plt.scatter(open_prs.keys(), open_prs.values())
  plt.xlabel('x')
  plt.ylabel('y')
  plt.title('t')
  plt.grid(axis='y')
  plt.tick_params(labelbottom=False)
  plt.savefig("results/RQ3/prs_plot.png", dpi=300, bbox_inches="tight")
  plt.close()



  # Plot the data & save the figure
  plt.bar(["GHA enabled DpBot", "Has Dependabot", "No Dependabot"],
    [len(dpBot_GHA_repos), len(dpBot_repos), len(non_dpBot_repos)-len(dpBot_repos)])
  plt.ylabel('Number of repos')
  plt.title("Repo dependabot GHA status")
  plt.grid(axis='y')
  plt.text(x=0, y=len(dpBot_GHA_repos) + 5, s=f'{len(dpBot_GHA_repos)}', ha='center')
  plt.text(x=1, y=len(dpBot_repos) + 5, s=f'{len(dpBot_repos)}', ha='center')
  plt.text(x=2, y=len(non_dpBot_repos)-len(dpBot_repos) + 5, s=f'{len(non_dpBot_repos)-len(dpBot_repos)}', ha='center')
  plt.savefig("results/RQ3/repo_dp_statuses.png", dpi=300, bbox_inches="tight")
  plt.close()



print("start")
# get_repo_keys()
# get_repo_dpBot_statuses()
# get_dpBot_prs()
# get_days_since_last_commit()
make_figs()