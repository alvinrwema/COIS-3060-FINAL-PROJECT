import argparse
import base64
import hashlib
import io
import json
import os
import re
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests
import yaml
from dotenv import load_dotenv
from tqdm import tqdm

# Part 1: Project setup and data loading
# Here we use the project folder to locate the dataset, token and results.
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data'
CACHE = ROOT / 'cache' / 'rq1'
OUT = ROOT / 'results' / 'RQ1'
CUTOFF = '2025-12-31T23:59:59Z'
load_dotenv(ROOT / '.env')
os.environ.setdefault('MPLCONFIGDIR', str(CACHE / 'matplotlib'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

session = requests.Session()


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False))
    temporary.replace(path)


def batches(name, columns):
    # Here we read only the columns we need from each batch.
    local = DATA / (name + '.parquet')
    if local.exists():
        yield from pq.ParquetFile(local).iter_batches(columns=columns)
        return

    folder = Path.home() / '.cache/huggingface/datasets/taher-ghaleb___poly_ci' / name
    files = sorted(folder.glob('*/*/*train*.arrow'))
    if files:
        latest = max(files, key=lambda file: file.stat().st_mtime).parent
        for file in files:
            if file.parent == latest:
                with pa.memory_map(str(file)) as source:
                    for batch in pa.ipc.open_stream(source):
                        yield batch.select(columns)
        return

    from datasets import load_dataset
    table = load_dataset('taher-ghaleb/PolyCI', name, split='train', streaming=True,
                         cache_dir=str(CACHE / 'datasets'))
    for batch in table.select_columns(columns).iter(batch_size=5000):
        yield pa.RecordBatch.from_pydict(batch)


def archive_files():
    # The archive gives us files to check. A matching Git blob confirms
    # that the archived contents were also present at our cutoff.
    files = defaultdict(dict)
    with zipfile.ZipFile(DATA / 'YML-FILES.zip') as outer:
        archive = zipfile.ZipFile(io.BytesIO(outer.read('yml_files/python.zip')))
    for name in archive.namelist():
        parts = name.split('/')
        if len(parts) == 3 and parts[2].startswith('gha_'):
            repo = parts[1].replace('@', '/').lower()
            files[repo]['.github/workflows/' + parts[2][4:]] = name
    return archive, files


# Part 2: Selecting the repositories
# Here we use PolyCI for language, stars and GitHub Actions usage.
# GitHub tells us whether the repository is still public, active and original.
def candidates():
    python = {}
    names = set()
    for batch in batches('REPO_DETAILS', ['repo_name', 'language', 'stargazers_count', 'id']):
        for name, language, stars, repo_id in zip(*batch.to_pydict().values()):
            if not name:
                continue
            key = name.lower()
            names.add(key)
            if str(language).lower() == 'python':
                python[key] = (stars, repo_id)

    popular = {key for key, (stars, _) in python.items() if (stars or 0) >= 100}
    actions = set()
    for batch in batches('CI_SERVICES', ['repo_name', 'language', 'ci_services_list']):
        for name, language, services in zip(*batch.to_pydict().values()):
            if name and str(language).lower() == 'python' and 'github actions' in str(services).lower():
                actions.add(name.lower())

    selected = sorted(popular & actions)
    counts = {'PolyCI': len(names), 'Python': len(python), '100+ stars': len(popular),
              'GitHub Actions': len(selected)}
    if not selected:
        raise ValueError('No eligible PolyCI candidates. Check the table columns.')
    return counts, [(key, *python[key]) for key in selected]


class MissingEvidence(Exception):
    pass


def github(endpoint, **params):
    # Here we save successful pages so an interrupted run can continue.
    url = 'https://api.github.com/repos/' + endpoint
    key = hashlib.sha256(requests.Request('GET', url, params=params).prepare().url.encode()).hexdigest()
    file = CACHE / 'api' / key[:2] / (key + '.json')
    if file.exists():
        return json.loads(file.read_text())

    for attempt in range(5):
        try:
            response = session.get(url, params=params, timeout=(10, 45))
            status = response.status_code
            headers = response.headers
            if status == 200:
                page = [response.json(), 'next' in response.links]
                save_json(file, page)
                return page
            if status == 401:
                raise RuntimeError('GitHub rejected the token. Check .env.')
            reason = f'HTTP {status}'
            if status == 429 or (status == 403 and (
                    headers.get('X-RateLimit-Remaining') == '0' or
                    'rate limit' in response.text.lower() or 'Retry-After' in headers)):
                wait = int(headers.get('Retry-After', 60 * (attempt + 1)))
                if headers.get('X-RateLimit-Remaining') == '0':
                    wait = max(1, int(headers.get('X-RateLimit-Reset', 0)) - time.time() + 3)
                tqdm.write(f'GitHub rate limit reached. Waiting {wait:.0f} seconds.')
                time.sleep(wait)
                continue
            if status < 500:
                break
        except (requests.RequestException, ValueError) as error:
            reason = type(error).__name__
        time.sleep(2 ** attempt)
    raise MissingEvidence(f'{endpoint} {reason}')


def pages(endpoint, **params):
    page = 1
    while True:
        rows, more = github(endpoint, **params, per_page=100, page=page)
        yield from rows
        if not more:
            return
        page += 1


def metadata(repo, repo_id):
    today, _ = github(repo)
    if today['id'] != repo_id:
        raise MissingEvidence('Repository ID changed')
    for field in ['private', 'archived', 'fork']:
        if today[field]:
            return field
    if today.get('visibility', 'public') != 'public':
        return 'private'
    return 'eligible'


# Part 3: Getting the workflow files
# Here we use the latest commit returned for the default branch by our cutoff.
# We keep the commit and file IDs so each snapshot can be checked later.
def directory(repo, path, sha):
    items, _ = github(f'{repo}/contents/{path}', ref=sha)
    if not isinstance(items, list) or len(items) >= 1000:
        raise MissingEvidence('Incomplete directory listing')
    return {item['path']: item['sha'] for item in items}


def contents(repo, sha, archive, member=None):
    if member:
        raw = archive.read(member)
        header = f'blob {len(raw)}\0'.encode()
        if hashlib.sha1(header + raw).hexdigest() == sha:
            return raw, 'archive matched'
    blob, _ = github(f'{repo}/git/blobs/{sha}')
    if blob.get('encoding') != 'base64':
        raise MissingEvidence('Unsupported blob encoding')
    return base64.b64decode(blob['content']), 'GitHub'


def dependabot(repo, files, archive):
    configs = [name for name in ('.github/dependabot.yml', '.github/dependabot.yaml')
               if name in files]
    if not configs:
        return 'not configured', 'No configuration file'
    if len(configs) > 1:
        return 'unknown', 'Multiple configuration files'
    try:
        raw, _ = contents(repo, files[configs[0]], archive)
        data = yaml.safe_load(raw)
        updates = data.get('updates') if isinstance(data, dict) else None
        if isinstance(updates, list):
            ecosystems = [row.get('package-ecosystem') for row in updates if isinstance(row, dict)]
            if 'github-actions' in ecosystems:
                return 'configured', configs[0]
            if len(ecosystems) == len(updates) and all(isinstance(x, str) for x in ecosystems):
                return 'not configured', 'No github-actions ecosystem'
        return 'unknown', 'Invalid updates list'
    except (MissingEvidence, yaml.YAMLError, ValueError, RecursionError) as error:
        return 'unknown', str(error) if isinstance(error, MissingEvidence) else 'Invalid configuration'


def extract_steps(raw):
    try:
        data = yaml.safe_load(raw)
    except (yaml.YAMLError, ValueError, RecursionError):
        raise MissingEvidence('Could not parse workflow YAML')
    jobs = data.get('jobs') if isinstance(data, dict) else None
    if not isinstance(jobs, dict) or not jobs:
        raise MissingEvidence('Missing or invalid jobs')

    # Here we count each action and version once per file, even when
    # several jobs use it. We keep the original counts for Finding 2.
    references = Counter()
    for job in jobs.values():
        if not isinstance(job, dict):
            raise MissingEvidence('Invalid job')
        if 'uses' in job:
            continue
        steps = job.get('steps')
        if not isinstance(steps, list):
            raise MissingEvidence('Missing or invalid steps')
        for step in steps:
            if not isinstance(step, dict):
                raise MissingEvidence('Invalid step')
            if 'uses' not in step:
                continue
            value = str(step['uses']).strip()
            if value.startswith(('./', '../', 'docker://', '/')):
                continue
            name, _, version = value.partition('@')
            parts = name.split('/')
            if parts[2:4] == ['.github', 'workflows']:
                continue
            name = '/'.join([part.lower() for part in parts[:2]] + parts[2:])
            references[name, version] += 1
    return references


def workflows(repo, sha, archive, members, files=None):
    if files is not None and '.github/workflows' not in files:
        return {}
    listing = directory(repo, '.github/workflows', sha)
    result = {}
    for path, blob in listing.items():
        if not path.endswith(('.yml', '.yaml')):
            continue
        source = 'unavailable'
        try:
            raw, source = contents(repo, blob, archive, members.get(path))
            result[path] = (blob, source, extract_steps(raw), '')
        except MissingEvidence as error:
            result[path] = (blob, source, Counter(), str(error))
    return result


# Part 4: Getting action versions and releases
# Only stable numeric versions can be compared directly. A branch or
# commit hash alone does not tell us which major version was used.
def major(tag):
    match = re.fullmatch(r'[vV]?(\d+)(?:\.\d+){0,2}(?:\+[\w.-]+)?', tag)
    return int(match[1]) if match and len(match[1]) < 10 else None


def stable_dates(rows):
    dates = {}
    for row in rows:
        date = row.get('published_at')
        number = major(row['tag_name'])
        if (date and date <= CUTOFF and not row['draft'] and not row['prerelease']
                and number is not None):
            dates[number] = min(date, dates.get(number, date))
    return sorted((date, number) for number, date in dates.items())


@lru_cache(maxsize=None)
def releases(project):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+', project) or set(project.split('/')) & {'.', '..'}:
        return [], 'Unsupported action name'
    try:
        dates = stable_dates(pages(project + '/releases'))
        return dates, '' if dates else 'No comparable stable releases by cutoff'
    except MissingEvidence as error:
        return [], str(error)


def compare(action, version, date=CUTOFF):
    used = major(version)
    if used is None:
        return 'unknown', None, None, 'Unsupported version'
    dates, reason = releases('/'.join(action.split('/')[:2]))
    latest = max((number for published, number in dates if published <= date), default=None)
    if latest is None or used > latest:
        return 'unknown', latest, None, reason or 'No matching or newer major by this date'
    gap = latest - used
    return 'outdated' if gap else 'current', latest, gap, ''


def workflow_status(statuses):
    if 'outdated' in statuses:
        return 'outdated'
    if 'unknown' in statuses:
        return 'unknown'
    return 'current' if statuses else 'not applicable'


# Part 5: Measuring update delays for Finding 5
# Here we follow one action in one workflow at a time. If several versions
# appear together, we cannot tell which one was replaced.
def episodes(repo, revisions):
    events = []
    active = {}
    uncertain = set()
    unreadable = set()

    def finish(key, outcome, end):
        event = active.pop(key)
        event.update(outcome=outcome, observed_until=end, days=None)
        if outcome == 'updated':
            elapsed = datetime.fromisoformat(end) - datetime.fromisoformat(event['start'])
            event['days'] = elapsed.total_seconds() / 86400
        events.append(event)

    for index, (date, snapshot) in enumerate(revisions):
        end = revisions[index + 1][0] if index + 1 < len(revisions) else CUTOFF
        versions = defaultdict(list)
        for path, (_, _, refs, error) in snapshot.items():
            if error:
                events.append(dict(repo=repo, path=path, outcome='incomplete', reason=error, observed_until=date))
            for action, version in refs:
                versions[path, action].append(version)

        uncertain.intersection_update(versions)
        for key in list(active):
            if key not in versions:
                failed = key[0] in snapshot and snapshot[key[0]][3]
                finish(key, 'incomplete' if failed else 'removed', date)

        for key, tags in versions.items():
            path, action = key
            tag = tags[0]
            row = dict(repo=repo, path=path, action=action, version=tag)
            if path in unreadable:
                uncertain.add(key)
            if len(tags) != 1 or major(tag) is None:
                uncertain.add(key)
                if key in active:
                    finish(key, 'incomplete', date)
                else:
                    events.append(dict(**row, outcome='incomplete', observed_until=date,
                                       reason='Multiple versions or unsupported reference'))
                continue

            # A newer release can make an unchanged workflow outdated.
            # Updating to another old major leaves the original delay running.
            dates, _ = releases('/'.join(action.split('/')[:2]))
            checks = [date] + sorted({d for d, _ in dates if date < d <= end})
            for check in checks:
                status, _, _, why = compare(action, tag, check)
                if status == 'current':
                    uncertain.discard(key)
                if status == 'outdated' and key not in active and key not in uncertain:
                    active[key] = dict(**row, start=check)
                elif status == 'current' and key in active:
                    active[key]['updated_to'] = tag
                    finish(key, 'updated', check)
                elif status == 'unknown':
                    uncertain.add(key)
                    if key in active:
                        finish(key, 'incomplete', check)
                    else:
                        events.append(dict(**row, outcome='incomplete', observed_until=check, reason=why))
        unreadable = {path for path, item in snapshot.items() if item[3]}
    for key in list(active):
        finish(key, 'unresolved', CUTOFF)
    return events


def history(repo, sha, current, archive, members):
    commits = list(pages(repo + '/commits', sha=sha, path='.github/workflows', until=CUTOFF))
    revisions = []
    for commit in reversed(commits):
        date = commit['commit']['committer']['date']
        if date > CUTOFF or (revisions and date < revisions[-1][0]):
            raise MissingEvidence('Uncertain revision order')
        try:
            snapshot = workflows(repo, commit['sha'], archive, members)
        except MissingEvidence as error:
            if not str(error).endswith('HTTP 404'):
                raise
            files = directory(repo, '.github', commit['sha'])
            if '.github/workflows' in files:
                raise
            snapshot = {}
        revisions.append((date, snapshot))
    last = revisions[-1][1] if revisions else {}
    if {k: v[0] for k, v in last.items()} != {k: v[0] for k, v in current.items()}:
        raise MissingEvidence('Revision history does not reproduce cutoff workflows')
    return episodes(repo, revisions)


# Part 6: Checking each repository
# A missing snapshot leaves the workflow count unknown. We do not count
# files from an unverified archive as if we had observed them in December.
def inspect_repo(repo, stars, repo_id, archive, members):
    info = dict(repo=repo, polyci_id=repo_id, polyci_stars=stars, archive_count=len(members),
                checked_utc=datetime.now(timezone.utc).isoformat(), selection='unverified',
                snapshot='unknown', dependabot='unknown', reason='', commit='')
    flows, refs, delays = [], [], []
    result = dict(info=info, workflows=flows, references=refs, delays=delays)
    try:
        info['selection'] = metadata(repo, repo_id)
        if info['selection'] != 'eligible':
            return result
        commits, _ = github(repo + '/commits', until=CUTOFF, per_page=1)
        if not commits or commits[0]['commit']['committer']['date'] > CUTOFF:
            raise MissingEvidence('No verified commit by cutoff')
        sha = info['commit'] = commits[0]['sha']
        try:
            files = directory(repo, '.github', sha)
        except MissingEvidence as error:
            if not str(error).endswith('HTTP 404') or '.github' in directory(repo, '', sha):
                raise
            files = {}
        info['dependabot'], info['config_reason'] = dependabot(repo, files, archive)
        current = workflows(repo, sha, archive, members, files)
        info['snapshot'] = 'verified'
        info['archive_only_paths'] = '|'.join(sorted(set(members) - set(current)))
        for path, (blob, source, counts, error) in current.items():
            statuses = []
            for (action, version), count in counts.items():
                status, latest, gap, reason = compare(action, version)
                statuses.append(status)
                refs.append(dict(repo=repo, path=path, commit=sha, action=action, version=version,
                                 occurrences=count, used=major(version), latest=latest,
                                 gap=gap, status=status, reason=reason))
            flows.append(dict(repo=repo, path=path, blob=blob, source=source, reason=error,
                              status='unknown' if error else workflow_status(statuses)))
        delays.extend(history(repo, sha, current, archive, members))
    except MissingEvidence as error:
        info['reason'] = str(error)
        if info['selection'] == 'eligible':
            delays.append(dict(repo=repo, outcome='incomplete', reason=str(error)))
    return result


# Part 7: Saving the results
# Here we show the denominator for each rate. Missing evidence is kept
# separate from confirmed current references.
def percent(count, total):
    return round(100 * count / total, 2) if total else None


def breakdown(values, labels):
    counts = Counter(values)
    total = len(values)
    known = counts['outdated'] + counts['current']
    return dict(total=total, counts={label: counts[label] for label in labels},
                percent_of_total={label: percent(counts[label], total) for label in labels},
                classified=known, coverage_percent=percent(known, total),
                outdated_percent_of_classified=percent(counts['outdated'], known))


def stats(values):
    if not len(values):
        return dict(n=0, mean=None, median=None, minimum=None, maximum=None)
    return dict(n=len(values), mean=float(values.mean()), median=float(values.median()),
                minimum=float(values.min()), maximum=float(values.max()))


def chart(out, number, title, data, ylabel, xlabel=''):
    fig, ax = plt.subplots(figsize=(10, 5.6), layout='constrained')
    ax.set_title(f'Finding {number}. {title}', loc='left', pad=18, weight='bold', fontsize=14)
    counts = data.iloc[:, 0]
    if counts.sum() == 0:
        ax.text(.5, .5, 'No observations available', ha='center', transform=ax.transAxes)
        ax.set_xticks([])
    else:
        bars = ax.bar(range(len(counts)), counts, color='#5186b9', width=.72)
        step = max(1, (len(counts) + 14) // 15)
        ax.set_xticks(range(0, len(counts), step), counts.index[::step])
        ax.margins(y=.18)
        if len(counts) <= 12:
            labels = [f'{n:,} ({n / counts.sum():.1%})' for n in counts]
            ax.bar_label(bars, labels, padding=4, fontsize=9, rotation=30 if len(counts) > 7 else 0)
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', alpha=.2)
    ax.set_axisbelow(True)
    fig.savefig(out / f'Finding {number}.png', dpi=180)
    plt.close(fig)


def distribution_chart(out, repos):
    # Here we group repositories by how many outdated references we found.
    ranges = pd.cut(repos.outdated, [-1, 0, 5, 10, 20, float('inf')],
                    labels=['0', '1–5', '6–10', '11–20', '21+'])
    counts = ranges.value_counts(sort=False)
    fig, ax = plt.subplots(figsize=(10, 6.4))
    fig.subplots_adjust(left=.1, right=.97, bottom=.16, top=.84)
    fig.suptitle('Finding 4.1. Distribution of outdated references across repositories',
                 y=.96, fontsize=16, weight='bold')
    bars = ax.bar(counts.index.tolist(), counts, width=.63, color='#4c84b1')
    ax.bar_label(bars, padding=6, fontsize=15, weight='bold')
    ax.set_ylim(0, max(1, counts.max() * 1.18))
    ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=7))
    ax.set_xlabel('Confirmed outdated references per repository', fontsize=14, labelpad=14)
    ax.set_ylabel('Repositories', fontsize=14, labelpad=10)
    ax.tick_params(length=0, pad=9, labelsize=13)
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#e2e2e2', linewidth=1.4)
    fig.savefig(out / 'Finding 4.1.png', dpi=180)
    plt.close(fig)


def repository_charts(out, top, share):
    _, ranking = plt.subplots(figsize=(11, 6), layout='constrained')
    _, contribution = plt.subplots(figsize=(10, 4), layout='constrained')
    ranking.set_title('Finding 4.2. Top 10 repositories by outdated references', loc='left')
    contribution.set_title('Finding 4.3. Share of all confirmed outdated references', loc='left')
    if top.empty:
        for ax in [ranking, contribution]:
            ax.text(.5, .5, 'No confirmed outdated references', ha='center', transform=ax.transAxes)
            ax.set_axis_off()
    else:
        bars = ranking.barh(top.index[::-1], top.outdated[::-1], color='#5186b9')
        ranking.bar_label(bars, padding=5)
        ranking.margins(x=.1)
        bars = contribution.barh(share.index, share.references, color=['#e38b3e', '#5186b9'])
        labels = [f'{n:,} ({n / share.references.sum():.1%})' for n in share.references]
        contribution.bar_label(bars, labels, padding=5)
        contribution.margins(x=.23)
        contribution.invert_yaxis()
    for number, ax in [('4.2', ranking), ('4.3', contribution)]:
        ax.spines[['top', 'right']].set_visible(False)
        ax.figure.savefig(out / f'Finding {number}.png', dpi=180)
        plt.close(ax.figure)


def update_delay_chart(out, days):
    # Here we group successful updates by the time it took to become current.
    labels = ['Less than 30 days', '30–89 days', '90–179 days', '180–364 days', '365+ days']
    ranges = pd.cut(days, [0, 30, 90, 180, 365, float('inf')], right=False, labels=labels)
    counts = ranges.value_counts(sort=False)
    total = len(days)

    fig, ax = plt.subplots(figsize=(12, 6.5))
    fig.subplots_adjust(left=.1, right=.98, bottom=.16, top=.8)
    fig.suptitle('Finding 5 — Time Taken for Outdated Actions to Become Current',
                 y=.96, fontsize=17, weight='bold')
    fig.text(.5, .865, f'{total:,} successful update episodes', ha='center',
             fontsize=13, color='#444444')
    bars = ax.bar(labels, counts, width=.63, color='#4c84b1')
    if total:
        values = [f'{n:,} ({n / total:.1%})' for n in counts]
        ax.bar_label(bars, values, padding=6, fontsize=12, weight='bold')
    ax.set_ylim(0, max(1, counts.max() * 1.17))
    ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, nbins=7))
    ax.set_xlabel('Time Taken to Become Current (Days)', fontsize=14, labelpad=14)
    ax.set_ylabel('Number of Successful Updates', fontsize=14, labelpad=10)
    ax.tick_params(length=0, pad=9, labelsize=12)
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#e2e2e2', linewidth=1.4)
    fig.savefig(out / 'Finding 5.png', dpi=180)
    plt.close(fig)


def dependabot_chart(out, groups):
    # Here each bar represents all classified references in one group.
    # We leave the bar empty if there are no references to compare.
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.set(xlim=(0, 1), ylim=(.09, 1))
    ax.set_axis_off()
    ax.set_title('Finding 6. Comparison of action reference outdatedness',
                 loc='left', weight='bold', fontsize=16, pad=16)
    colors = ['#e38b3e', '#5186b9']
    for x, color, label in zip([.01, .21], colors, ['Outdated', 'Current']):
        ax.scatter(x, .94, color=color, s=105)
        ax.text(x + .02, .94, label, va='center', fontsize=12, color='#555555')
    for group, label, y in zip(groups, ['With Dependabot', 'Without Dependabot'], [.56, .15]):
        total = group['classified_refs']
        old = group['outdated_refs']
        ax.text(0, y + .2, label, fontsize=14, weight='medium')
        ax.text(1, y + .2, f'{total:,} classified references', ha='right', color='#555555')
        if not total:
            ax.text(0, y + .08, 'No classified references available', color='#666666')
            continue
        left = 0
        for count, color in zip([old, total - old], colors):
            width = count / total
            ax.barh(y + .075, width, height=.15, left=left, color=color)
            if width >= .09:
                ax.text(left + width / 2, y + .075, f'{width:.1%}', ha='center',
                        va='center', color='white', fontsize=13, weight='bold')
            else:
                ax.text(left, y - .05, f'{width:.1%}', ha='left' if left == 0 else 'right')
            left += width
    fig.savefig(out / 'Finding 6.png', dpi=180, bbox_inches='tight', pad_inches=.3)
    plt.close(fig)


def report(out, counts, results, work):
    def table(key, columns):
        return pd.DataFrame([row for record in results for row in record[key]], columns=columns.split())

    selection = pd.DataFrame([record['info'] for record in results])
    counts['checked'] = len(selection)
    counts['verified metadata'] = int((selection.selection != 'unverified').sum())
    remaining = counts['verified metadata']
    for reason, label in [('private', 'public'), ('archived', 'not archived'), ('fork', 'not fork')]:
        remaining -= int((selection.selection == reason).sum())
        counts[label] = remaining
    counts['verified snapshots'] = int((selection.snapshot == 'verified').sum())

    flows = table('workflows', 'repo path blob source status reason')
    refs = table('references', 'repo path commit action version occurrences used latest gap status reason')
    delays = table('delays', 'repo path action version start observed_until outcome updated_to days reason')
    outdated = refs[refs.status == 'outdated']
    outdated.to_csv(out / 'outdated_cases.csv', index=False)
    summary = {'observation_utc': CUTOFF, 'selection': counts,
               'selection_outcomes': dict(Counter(selection.selection))}
    labels = ['outdated', 'current', 'unknown']
    for number, frame, title, categories in [
        ('1', flows, 'Workflow outdatedness', labels + ['not applicable']),
        ('2', refs, 'Unique action reference outdatedness', labels)
    ]:
        result = breakdown(frame.status, categories)
        summary['Finding ' + number] = result
        chart(out, number, title, pd.Series(result['counts']).to_frame(), 'Count')
    raw = int(refs.occurrences.sum())
    summary['Finding 2'].update(raw=raw, duplicates_removed=raw - len(refs), unique=len(refs))

    gaps = outdated.gap.astype(int)
    summary['Finding 3'] = stats(gaps)
    # Here we group larger gaps only for the chart so the statistics keep their exact values.
    counts = gaps.clip(upper=5).value_counts().reindex(range(1, 6), fill_value=0)
    distribution = counts.rename(index={5: '5+'}).to_frame('references')
    chart(out, '3', 'Major version gaps', distribution, 'Outdated references', 'Major versions behind')

    # Finding 4 includes zero counts. We separate repositories where some
    # evidence is missing so a zero does not imply everything is current.
    repos = selection[selection.selection == 'eligible'].set_index('repo').copy()
    for label in labels:
        repos[label] = refs[refs.status == label].repo.value_counts().reindex(repos.index, fill_value=0)
    repos['classified'] = repos.outdated + repos.current
    repos['complete'] = ((repos.snapshot == 'verified') & (repos.unknown == 0) &
                         ~repos.index.isin(flows[flows.reason != ''].repo))
    repos['rate_percent'] = 100 * repos.outdated / repos.classified.replace(0, float('nan'))
    repos['status'] = ['outdated' if row.outdated else 'unknown' if not row.complete else
                       'current' if row.current else 'not applicable' for row in repos.itertuples()]
    top = repos[repos.outdated > 0].nlargest(10, 'outdated')[['outdated']]
    contribution = int(top.outdated.sum())
    share = pd.DataFrame({'references': [contribution, len(outdated) - contribution]},
                         index=['Top 10', 'Other repositories'])
    summary['Finding 4.1'] = dict(repositories=len(repos), incomplete=int((~repos.complete).sum()),
                                  with_outdated=int((repos.outdated > 0).sum()))
    summary['Finding 4.2'] = top.outdated.to_dict()
    summary['Finding 4.3'] = dict(top_10=contribution, total=len(outdated),
                                  percent=percent(contribution, len(outdated)))
    distribution_chart(out, repos)
    repository_charts(out, top, share)

    days = delays[delays.outcome == 'updated'].days.astype(float)
    summary['Finding 5'] = dict(outcomes=dict(Counter(delays.outcome)), update_days=stats(days))
    update_delay_chart(out, days)

    # Finding 6 compares observed groups. A repository is outdated if it
    # has at least one confirmed outdated reference.
    groups = []
    for name in ['configured', 'not configured', 'unknown']:
        group = repos[repos.dependabot == name]
        known = int(group.status.isin(['current', 'outdated']).sum())
        affected = int((group.status == 'outdated').sum())
        groups.append(dict(dependabot=name, repositories=len(group), classified_repos=known,
                           outdated_repos=affected, repository_percent=percent(affected, known),
                           classified_refs=int(group.classified.sum()), outdated_refs=int(group.outdated.sum()),
                           pooled_percent=percent(int(group.outdated.sum()), int(group.classified.sum())),
                           mean_repo_percent=round(float(group.rate_percent.mean()), 2) if group.rate_percent.count() else None))
    summary['Finding 6'] = groups
    dependabot_chart(out, groups)
    save_json(work / 'summary.json', summary)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pilot', type=int, help='Check only the first N candidates')
    parser.add_argument('--retry', action='store_true', help='Recheck incomplete repositories')
    args = parser.parse_args()
    if args.pilot is not None and args.pilot < 1:
        parser.error('Use a positive pilot size')
    session.headers['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    work = CACHE / (f'pilot_{args.pilot}' if args.pilot else 'full')
    out = work / 'results' if args.pilot else OUT
    out.mkdir(parents=True, exist_ok=True)
    counts, selected = candidates()
    print(counts, flush=True)
    if args.pilot:
        selected = selected[:args.pilot]
    save_json(work / 'polyci_counts.json', counts)
    archive, files = archive_files()
    results = []
    for repo, stars, repo_id in tqdm(selected, desc='Checking repositories'):
        file = work / 'progress' / f'{repo_id}.json'
        result = json.loads(file.read_text()) if file.exists() else None
        if result and args.retry and (any(row['outcome'] == 'incomplete' for row in result['delays']) or
                                     result['info']['reason'] or result['info']['dependabot'] == 'unknown'
                                     or any(ref['status'] == 'unknown' for ref in result['references'])):
            result = None
        if not result:
            result = inspect_repo(repo, stars, repo_id, archive, files[repo])
            save_json(file, result)
        results.append(result)
        if len(results) % 25 == 0:
            save_json(work / 'run_status.json', dict(processed=len(results), candidates=len(selected),
                                                    last_repo=repo, complete=False))
    archive.close()
    report(out, counts, results, work)
    save_json(work / 'run_status.json', dict(processed=len(results), candidates=len(selected), complete=True))
    print('Results saved in', out)


if __name__ == '__main__':
    main()
