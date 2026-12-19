"""Save a copy of each case's shared resource inside its snapshot, under _resource/,
so agents need no network. Google Docs come from gog; web pages from Exa."""
import json, subprocess, os, re, glob
for p in sorted(glob.glob('cases/*/case.json')):
    c = json.load(open(p)); d = f"/tmp/psp/{c['id']}/ws/_resource"; os.makedirs(d, exist_ok=True)
    for i, u in enumerate(c['urls']):
        out = f'{d}/{i+1}.md'
        m = re.search(r'docs.google.com/document/d/([^/]+)', u)
        if m:
            args = ['gog', '-a', 'you@example.com', 'docs', 'cat', m.group(1)]
            # the [name] doc gained a Summary tab after the post; the transcript is what existed then
            args += ['--tab', 'Transcript'] if c['id'] == 'person-coaching' else ['--all-tabs']
            txt = subprocess.run(args, capture_output=True, text=True, cwd='/tmp').stdout
        else:
            r = subprocess.run(['exa-pp-cli', 'contents', '--urls', u, '--text', 'true', '--json'], capture_output=True, text=True)
            try:
                j = json.loads(r.stdout); res = (j['results']['results'] or [{}])[0]
                txt = f"# {res.get('title','')}\n\n{res.get('text','')}"
            except Exception as e: txt = ''
        open(out, 'w').write(f'Source: {u}\n\n{txt[:60000]}')
        print(c['id'], u[:70], len(txt))
