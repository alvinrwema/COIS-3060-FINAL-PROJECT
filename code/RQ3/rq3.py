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

  max = 10
  i = 0
  # min = -1

  for k in repo_keys.keys():
    # if i < min:
    #   i += 1
    #   continue
    if i < max:
      i += 1
    else:
      break

    # fetches the dependabot.yml or dependabot.yaml files if they exist
    for filetype in {"yml", "yaml"}:
      resp = requests.get(f"https://api.github.com/repos/{k}/contents/.github/dependabot.{filetype}", headers=HEADERS)
      
      if resp.status_code == 200:
        dependabot_repos.append(k)

        # get the contents of the yml file
        raw_yaml = base64.b64decode(resp.json()["content"]).decode("utf-8")
        config = yaml.safe_load(raw_yaml) or {}
        updates = config.get("updates") or []
        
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
      elif filetype == "yaml":
        non_dependabot_repos.append(k)

      # save the GHA dpBot dict to a file
      with open("results/RQ3/dpBot_GHA_repo_keys.json", "w", encoding="utf-8") as file:
            json.dump(dependabot_GHA_repos, file, indent=4)

      print("Has GHA enabled for dependabot", len(dependabot_GHA_repos))
      print("Has dependabot configured", len(dependabot_repos))
      print("Doesn't have dependabot configured", len(non_dependabot_repos))
      print("Has an ignore list", len(has_ignore_tag_repos))

      # Plot the data & save the figure
      plt.bar(["GHA enabled DpBot", "Has Dependabot", "No Dependabot"],
        [len(dependabot_GHA_repos), len(dependabot_repos), len(non_dependabot_repos)])
      plt.ylabel('Number of repos')
      plt.title("Repo dependabot GHA status")
      plt.grid(axis='y')
      plt.savefig("results/RQ3/repo_dp_statuses.png", dpi=300, bbox_inches="tight")
      plt.close()


get_repo_keys()
get_repo_dpBot_statuses()