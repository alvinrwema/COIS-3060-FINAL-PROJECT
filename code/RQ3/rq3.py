import numpy
import pandas as pd
from pathlib import Path
import json

# Read the csv with the rq1 results, extract each unique repo key & save it to a file
def get_repo_keys():
  df_comments = pd.read_csv("results/RQ1/outdated_cases.csv")
  repo_keys = dict()

  for row in df_comments.itertuples():
    repo_keys[row[1]] = repo_keys.get(row[1], True)

  print("Number of repos: ", len(repo_keys))

  with open("results/RQ3/repo_keys.json", "w", encoding="utf-8") as file:
      json.dump(repo_keys, file, indent=4)

get_repo_keys()