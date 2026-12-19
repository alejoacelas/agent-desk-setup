"""Grade the predicted posts. Three judges (Opus, Astra, Neon), each blind to which model wrote what.
Call A (blind): the real post is hidden among the predictions; judges score voice and concision.
Call B: judges see the real post and mark which of its core points each prediction carries.
usage: judge.py points | judge.py grade | judge.py report"""
import json, subprocess, os, sys, glob, re, random, datetime, statistics as st
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = '/tmp/slackvoice'
NAMES = json.load(open(f'{HERE}/cases/names.json'))
MODELS = ('opus', 'astra', 'neon')
def norm(t):
    t = re.sub(r'<@(U[A-Z0-9]+)>', lambda m: '@' + NAMES.get(m.group(1), 'someone'), t)
    t = re.sub(r'<(https?://[^|>]+)\|([^>]+)>', r'[\2](\1)', t); t = re.sub(r'<(https?://[^>]+)>', r'\1', t)
    t = t.replace('&gt;', '>').replace('&amp;', '&').replace('&lt;', '<')
    for a, b in (('’', "'"), ('‘', "'"), ('“', '"'), ('”', '"'), (' ', ' ')): t = t.replace(a, b)
    return t.strip()
def ask(model, prompt):
    env = dict(os.environ); cwd = '/tmp/psp/probe'
    if model == 'opus':
        env['ANTHROPIC_AUTH_TOKEN'] = env['BB_ACCOUNT_POOL_PARENT_TOKEN']
        cmd = ['claude', '-p', '--model', 'opus', '--tools', '', '--setting-sources', '', '--strict-mcp-config', prompt]
    elif model == 'astra':
        env['CODEX_HOME'] = '/tmp/psp/codexhome'; of = f'/tmp/psp/j-{os.getpid()}-{random.random()}.txt'
        cmd = ['codex', 'exec', '-m', 'gpt-6.2-astra', '-s', 'read-only', '--skip-git-repo-check', '--disable', 'apps', '--ephemeral', '-o', of, prompt]
    else:
        env['HOME'] = '/tmp/psp/ghome'; cmd = ['agy', '--model', 'gemini-4-neon-medium', '--sandbox', '-p=' + prompt]
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
    out = open(of).read() if model == 'astra' and os.path.exists(of) else r.stdout
    m = re.search(r'\{.*\}', out, re.S)
    return json.loads(m.group(0)) if m else None
def cases(): return [json.load(open(p)) for p in sorted(glob.glob(f'{HERE}/cases/*/case.json'))]
def real(c): return norm(open(f"{HERE}/cases/{c['id']}/real.txt").read())
def earlier_posts(c, n=12):
    ms = []
    for f in ('tma.json', 'champh.json'):
        for m in json.load(open(f'{SRC}/{f}')):
            top = not m.get('thread_ts') or m['thread_ts'] == m['ts']
            if m.get('user') == 'U00000001' and top and not m.get('subtype') and float(m['ts']) < float(c['ts']) - 120 and len(m['text']) > 100:
                ms.append(m)
    ms.sort(key=lambda m: float(m['ts']))
    return [norm(m['text']) for m in ms[-n:]]
def candidates(c):
    out = []
    for m in MODELS:
        for p in sorted(glob.glob(f"{HERE}/runs/{c['id']}/{m}-*.txt")):
            t = norm(open(p).read())
            if len(t) > 20: out.append({'src': os.path.basename(p)[:-4], 'text': t})
    return out
A = """You are grading Slack posts for how well they match one person's writing.

Below are {n} posts that Alejo wrote earlier in the same Slack workspace, then {k} candidate posts, labelled with letters. All candidates share the same thing in the #{channel} channel. Some or all were written by AI models imitating him; do not assume any particular one is real.

Score every candidate on two things, each from 1 to 5 (decimals not allowed):

voice: Would someone who has read Alejo's earlier posts believe he typed this one? Judge the wording, rhythm, how it opens and ends, hedges, punctuation and formatting habits, level of polish, and what kind of thing he chooses to say. 5 = indistinguishable from him. 3 = plausible but with clear tells. 1 = obviously not him.

concise: Does the post get its message across clearly in few words? Judge this independently of Alejo. A high score needs all of: the opening makes sense alone and says the thing plainly; concrete wording over abstract labels; every sentence changes what the reader knows or does; no hype, filler, restating, or a summary of a linked document that the reader could get from the link. 5 = nothing to cut and nothing unclear. 3 = clear but a third could go, or short but vague. 1 = padded or confusing.

=== ALEJO'S EARLIER POSTS ===
{ref}

=== CANDIDATES ===
{cands}

Reply with only a JSON object of this shape, one entry per candidate letter:
{{"A": {{"voice": 3, "concise": 4, "note": "at most 15 words on the main tell or flaw"}}, ...}}"""
B = """You are checking whether predicted Slack posts carry the same points as the post a person really wrote.

The real post, by Alejo in #{channel}:
---
{real}
---

Its core points:
{points}

Below are {k} predictions of that post, labelled with letters. For each prediction, say for each core point whether the prediction conveys it (same meaning in any wording counts; a vaguer or different claim does not). Also count "added": the number of substantive points the prediction makes that the real post does not make at all (a takeaway, a claim, an offer or a request; ignore greetings and link text).

=== PREDICTIONS ===
{cands}

Reply with only a JSON object of this shape, one entry per letter, with one true/false per core point in order:
{{"A": {{"points": [true, false], "added": 2}}, ...}}"""
def block(items): return '\n\n'.join(f'--- {l} ---\n{t}' for l, t in items)
def setup(c):
    rnd = random.Random(c['id']); cs = candidates(c)
    a = cs + [{'src': 'real', 'text': real(c)}]; rnd.shuffle(a)
    b = list(cs); rnd.shuffle(b)
    L = 'ABCDEFGHIJKLMN'
    return [(L[i], x) for i, x in enumerate(a)], [(L[i], x) for i, x in enumerate(b)]
if sys.argv[1] == 'points':
    txt = '\n\n'.join(f"=== {c['id']} ===\n{real(c)}" for c in cases())
    r = ask('opus', "For each Slack post below, list its core points: the 2 to 5 things the author most wants readers to take away or do, each as one short plain sentence. Count the shared link itself as a point only as 'shares X'. Leave out asides.\n\n" + txt + '\n\nReply with only a JSON object mapping each post id to a list of strings.')
    json.dump(r, open(f'{HERE}/cases/points.json', 'w'), indent=1, ensure_ascii=False); print(json.dumps(r, indent=1, ensure_ascii=False))
if sys.argv[1] == 'grade':
    pts = json.load(open(f'{HERE}/cases/points.json')); os.makedirs(f'{HERE}/grades', exist_ok=True)
    def job(c, j, kind):
        out = f"{HERE}/grades/{c['id']}-{j}-{kind}.json"
        if os.path.exists(out): return
        a, b = setup(c)
        if kind == 'A':
            ref = earlier_posts(c)
            p = A.format(n=len(ref), k=len(a), channel=c['channel'], ref='\n\n---\n\n'.join(ref), cands=block((l, x['text']) for l, x in a))
            key = {l: x['src'] for l, x in a}
        else:
            p = B.format(channel=c['channel'], real=real(c), k=len(b), points='\n'.join(f'{i+1}. {s}' for i, s in enumerate(pts[c['id']])), cands=block((l, x['text']) for l, x in b))
            key = {l: x['src'] for l, x in b}
        for _ in range(2):
            try:
                r = ask(j, p)
                if r and set(r) >= set(key): break
            except Exception as e: r = None
        if r: json.dump({'key': key, 'grades': r}, open(out, 'w'), indent=1)
        print(c['id'], j, kind, 'ok' if r else 'FAILED', flush=True)
    with ThreadPoolExecutor(9) as ex:
        for c in cases():
            for j in MODELS:
                for kind in 'AB': ex.submit(job, c, j, kind)
if sys.argv[1] == 'report':
    rows = {}   # (case, src) -> lists per metric
    for c in cases():
        rw = len(real(c).split())
        for x in candidates(c) + [{'src': 'real', 'text': real(c)}]:
            rows[(c['id'], x['src'])] = {'voice': [], 'concise': [], 'cover': [], 'added': [], 'len': len(x['text'].split()) / rw, 'text': x['text']}
        for p in glob.glob(f"{HERE}/grades/{c['id']}-*.json"):
            g = json.load(open(p))
            for l, src in g['key'].items():
                e = g['grades'].get(l) or {}; r = rows[(c['id'], src)]
                if 'voice' in e: r['voice'].append(e['voice']); r['concise'].append(e['concise'])
                if 'points' in e: r['cover'].append(sum(map(bool, e['points'])) / max(1, len(e['points']))); r['added'].append(e.get('added', 0))
    mean = lambda v: st.mean(v) if v else float('nan')
    for r in rows.values():
        for k in ('voice', 'concise', 'cover', 'added'): r[k] = mean(r[k])
    json.dump({f'{a}/{b}': r for (a, b), r in rows.items()}, open(f'{HERE}/results.json', 'w'), indent=1, ensure_ascii=False)
    print(f"{'who':8}{'n':>4}{'voice':>7}{'points':>8}{'added':>7}{'concise':>9}{'length':>8}")
    for m in MODELS + ('real',):
        rs = [r for (cid, s), r in rows.items() if s.split('-')[0] == m]
        print(f"{m:8}{len(rs):>4}{mean([r['voice'] for r in rs]):>7.2f}{mean([r['cover'] for r in rs if r['cover']==r['cover']]) if m!='real' else float('nan'):>8.2f}"
              f"{mean([r['added'] for r in rs if r['added']==r['added']]) if m!='real' else float('nan'):>7.2f}{mean([r['concise'] for r in rs]):>9.2f}{mean([r['len'] for r in rs]):>8.2f}")
    print('\nper judge (voice / concise), rows = who was graded')
    for j in MODELS:
        acc = {m: ([], []) for m in MODELS + ('real',)}
        for p in glob.glob(f'{HERE}/grades/*-{j}-A.json'):
            g = json.load(open(p))
            for l, src in g['key'].items():
                e = g['grades'].get(l) or {}
                if 'voice' in e: acc[src.split('-')[0]][0].append(e['voice']); acc[src.split('-')[0]][1].append(e['concise'])
        print(' judge', j, ' '.join(f"{m}:{mean(a):.2f}/{mean(b):.2f}" for m, (a, b) in acc.items()))
    print('\nper case: voice, points, concise, length for each sample')
    for c in cases():
        print(c['id'], ' real voice %.1f concise %.1f' % (rows[(c['id'], 'real')]['voice'], rows[(c['id'], 'real')]['concise']))
        for (cid, s), r in sorted(rows.items()):
            if cid == c['id'] and s != 'real': print(f"   {s:9} {r['voice']:.1f} {r['cover']:.2f} {r['concise']:.1f} {r['len']:.2f}")
