"""Build one eval case per Slack post: the real post, and a copy of desk as it was
just before the post existed anywhere in desk. Snapshots go to /tmp/psp (not kept)."""
import json, subprocess, re, os, sys, datetime, shutil
DESK = os.path.expanduser('~/best/systems/desk')
SRC = '/tmp/slackvoice'
OUT = '/tmp/psp'
# id, channel, ts, resource urls given to the agent (the thing he wanted to share)
CASES = [
 ('person-claude-md', 'too-much-ai', '1763000000.000100', ['https://github.com/example-user/dotfiles/blob/master/claude/CLAUDE.md']),
 ('ai-watch', 'too-much-ai', '1763000001.000100', None),
 ('person-video', 'too-much-ai', '1763000002.000100', ['https://www.youtube.com/watch?v=<id>', 'https://github.com/example-user/agent-emacs']),
 ('author-site', 'too-much-ai', '1763000003.000100', ['https://example.com/']),
 ('toolkit', 'too-much-ai', '1763000004.000100', ['https://example.org/toolkit', 'https://github.com/example-org/toolkit']),
 ('org-call-1', 'ai-enablement-champions', '1763000005.000100', None),
 ('org-call-2', 'ai-enablement-champions', '1763000006.000100', None),
 ('printingpress', 'too-much-ai', '1763000007.000100', None),
 ('slack-cli', 'too-much-ai', '1763000008.000100', None),
 ('tool-maps', 'too-much-ai', '1763000009.000100', ['https://example.com/']),
 ('org-job', 'too-much-ai', '1763000010.000100', ['https://jobs.example.com/org/<id>']),
 ('person-coaching', 'ai-enablement-champions', '1763000011.000100', ['https://docs.google.com/document/d/<doc id>/edit']),
]
msgs = {}
for f in ('tma.json', 'champh.json'):
    for m in json.load(open(f'{SRC}/{f}')): msgs[m['ts']] = m
def git(*a): return subprocess.run(['git', '-C', DESK, *a], capture_output=True, text=True).stdout
def phrases(text):
    plain = re.sub(r'<[^>]+>', ' ', text)
    out = []
    for sent in re.split(r'[\n.!?]', plain):
        w = sent.split()
        if len(w) >= 7: out.append(' '.join(w[1:7]))
    return out[:6]
for cid, chan, ts, urls in CASES:
    m = msgs[ts]; text = m['text']
    if urls is None: urls = re.findall(r'<(https?://[^|>]+)', text)
    when = datetime.datetime.fromtimestamp(float(ts), datetime.UTC)
    commit = git('rev-list', '-1', f'--before={int(float(ts))}', 'HEAD').strip()
    # step back past any commit that already holds wording of the post (drafts, scheduled copies)
    leaks = []
    for p in phrases(text):
        first = git('log', '--reverse', '--format=%H %ct', '-S', p).split('\n')[0].split()
        if first and int(first[1]) <= int(git('show', '-s', '--format=%ct', commit).strip()):
            leaks.append((p, first[0]))
            commit = git('rev-parse', first[0] + '^').strip()
    cdate = git('show', '-s', '--format=%cI', commit).strip()
    ws = f'{OUT}/{cid}/ws'
    shutil.rmtree(f'{OUT}/{cid}', ignore_errors=True); os.makedirs(ws)
    subprocess.run(f'git -C {DESK} archive {commit} | tar -x -C {ws} --exclude="*.mp4"', shell=True, check=True)
    hit = [p for p in phrases(text) if subprocess.run(['grep', '-rlF', p, ws], capture_output=True, text=True).stdout]
    os.makedirs(f'cases/{cid}', exist_ok=True)
    open(f'cases/{cid}/real.txt', 'w').write(text)
    json.dump({'id': cid, 'channel': chan, 'ts': ts, 'posted': when.isoformat(), 'urls': urls,
               'snapshot_commit': commit, 'snapshot_time': cdate, 'stepped_back_for': leaks},
              open(f'cases/{cid}/case.json', 'w'), indent=1)
    print(cid, when.strftime('%m-%d %H:%M'), 'snap', cdate, 'leaks', len(leaks), 'still-present', hit, urls)
