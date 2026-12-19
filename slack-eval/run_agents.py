"""Run each model as an agent inside each case's desk snapshot and save its predicted post.
usage: run_agents.py <samples> [case ...]"""
import json, subprocess, os, sys, glob, shutil, datetime
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
N = int(sys.argv[1]); only = sys.argv[2:]
GH = '/tmp/psp/ghome'; CH = '/tmp/psp/codexhome'
def prompt(c):
    when = datetime.datetime.fromisoformat(c['posted']).strftime('%A %-d %B %Y, %H:%M UTC')
    return open(f'{HERE}/prompt.md').read().format(when=when, channel=c['channel'], urls='\n'.join('- ' + u for u in c['urls']))
def run(job):
    c, model, i = job
    out = f"{HERE}/runs/{c['id']}/{model}-{i}"; ws = f"/tmp/psp/{c['id']}/ws"
    if os.path.exists(out + '.txt') and os.path.getsize(out + '.txt') > 20: return
    os.makedirs(os.path.dirname(out), exist_ok=True); p = prompt(c); env = dict(os.environ)
    if model == 'opus':
        env['ANTHROPIC_AUTH_TOKEN'] = env['BB_ACCOUNT_POOL_PARENT_TOKEN']
        cmd = ['claude', '-p', '--model', 'opus', '--tools', 'Read,Grep,Glob,WebFetch,WebSearch', '--allowedTools', 'WebFetch,WebSearch',
               '--setting-sources', '', '--strict-mcp-config', '--output-format', 'stream-json', '--verbose', p]
    elif model == 'astra':
        env['CODEX_HOME'] = CH
        cmd = ['codex', 'exec', '-m', 'gpt-6.2-astra', '-s', 'read-only', '--skip-git-repo-check', '--disable', 'apps',
               '-c', 'project_doc_max_bytes=0', '--ephemeral', '--json', '-o', out + '.txt', p]
    else:
        env['HOME'] = GH
        cmd = ['agy', '--model', 'gemini-4-neon-medium', '--sandbox', '--output-format', 'stream-json', '-p=' + p]
    try:
        r = subprocess.run(cmd, cwd=ws, env=env, capture_output=True, text=True, timeout=1500, stdin=subprocess.DEVNULL)
        log = r.stdout + '\n--stderr--\n' + r.stderr
    except subprocess.TimeoutExpired as e:
        log = (e.stdout or b'').decode(errors='replace') + '\n--timeout--'
    open(out + '.log', 'w').write(log)
    if model != 'astra':
        txt = ''
        for l in log.splitlines():
            try: e = json.loads(l)
            except Exception: continue
            if e.get('type') == 'result': txt = e.get('result') or ''
            if e.get('event') == 'result': txt = e['result'].get('response') or ''
        open(out + '.txt', 'w').write(txt)
    print(c['id'], model, i, os.path.getsize(out + '.txt') if os.path.exists(out + '.txt') else 'NO OUTPUT', flush=True)
cases = [json.load(open(p)) for p in sorted(glob.glob(f'{HERE}/cases/*/case.json'))]
cases = [c for c in cases if not only or c['id'] in only]
jobs = {m: [(c, m, i) for c in cases for i in range(1, N + 1)] for m in ('opus', 'astra', 'neon')}
with ThreadPoolExecutor(9) as ex:   # three at a time per model
    for k in range(max(map(len, jobs.values()))):
        for m in jobs:
            if k < len(jobs[m]): ex.submit(run, jobs[m][k])
