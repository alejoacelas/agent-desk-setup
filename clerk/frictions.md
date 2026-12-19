# Frictions

Things that made a pipeline run harder than it should have been, or behaved in a way
nobody intended. Each entry names the class of problem, not just this instance, and a
general fix. The docket raises every `open` entry until Alejo decides; the reply run
sets `status:` to `fixed <date>`, `declined <date>: <reason>` or `deferred <date>`.

An entry whose fix waits on something a check can see says so in a line under its status,
and stays `open`:

- until: route xai live

The kinds are `route <name> live`, `file <path> exists`, `gmail sent <thread id>` and
`unit <name> ok` (`desk-pipeline/until.py`). The docket job runs the check before each
docket and sets the status to `fixed <date>` with what the check found, so the entry
stops reaching Alejo the day the condition holds. Never write "waits on Alejo" in a
status without one: nothing rechecks prose.

## 2026-11-01 vercel-logged-out

- status: merged into agent-credentials 2026-11-01 (earlier: partly fixed 2026-11-01: the services list is
  `~/work/clerk/docs/agent-services.md`, linked from the briefs; the Vercel
  token route waits on Alejo creating the token)
- seen: 28 Oct mail run (a project auto-deploys), 1 Nov reply run (digest entry 6, deleting the project), 1 Nov second reply run
  (Alejo saved a Vercel login to 1Password for the agent: `op` on the server has no account
  as `agent`, and agents don't type passwords into login forms anyway, so a saved password
  doesn't help. Chrome was logged in by then, so this run got as far as the final Delete
  click, which deletes data permanently and is left to Alejo.), 1 Nov third reply run (Alejo
  moved the "Vercel, log in with Google" item to `server-agents`: only the broker reads that
  vault, and only through a route's token reference; a Google login is not a token, so
  nothing changes), 1 Nov fourth reply run (Alejo added the Vercel token to `server-agents`;
  the project was already gone from Vercel by then. The route still isn't live: see
  broker-route-handoff)
- what: Chrome was logged out of Vercel both times, and the broker has no Vercel route, so
  the agent couldn't touch the project.
- class: services the agents act on that depend on a browser login nobody keeps alive.
- fix: list the services the agents act on (Vercel, Netlify, Supabase, GitHub, Google...)
  in one place, each with its route: a broker route with a token where the service has an
  API (Vercel does), otherwise a Chrome profile that stays logged in. Add a Vercel token
  route to the broker first. A password in 1Password is not a route: agents can't use one.

## 2026-11-01 gh-shadowed

- status: fixed 2026-11-01 (PATH set in every desk and mail unit, installed and reloaded;
  `/usr/bin/gh` kept, because the broker runs it as alejo for `gh auth token`)
- seen: 1 Nov reply run (digest entry 7)
- what: `gh` resolves to the unauthenticated `/usr/bin/gh`; the broker's wrapper is
  `~/.local/bin/gh`, which isn't on the jobs' PATH. The briefs say "`gh` goes through the
  broker", which is only true with the full path.
- class: broker wrappers shadowed by system binaries of the same name (`gh`, `gog`, `claude`).
- fix: set `PATH=%h/.local/bin:...` in every desk and mail systemd unit (or in
  `run_claude`'s env), and uninstall `/usr/bin/gh`.

## 2026-11-01 pipeline-not-in-git

- status: fixed 2026-11-01 (`~/work/desk-pipeline` is now a symlink into a checkout of
  alejoacelas/2026-09-agent-server at `~/work/2026-09-agent-server`; `~/work/gmail-sorting`
  is a checkout of alejoacelas/gmail-sorting; deploy docs say git pull, briefs say commit
  and push. Pre-git copies in `backup-2026-11-01/`. Not registered in desk: desk records
  work for people outside, and these repos are documented in the agent-server docs.)
- seen: 1 Nov reply run (editing replies.py, lib.py, jobs/digest.md, jobs/reply.md), 1 Nov
  third reply run (the server's gmail-sorting had drifted from GitHub: an older AGENTS.md
  and a DECISIONS.md the repository deleted on purpose)
- what: `~/work/desk-pipeline` and `~/work/gmail-sorting` aren't git repositories on the
  server, so agent edits to them are live with no history or review. Backups of today's
  originals are in `~/.local/share/desk-pipeline/backup-2026-11-01/`.
- class: server code edited in place with no version control.
- fix: make each a git repository (or a checkout of the repo they're deployed from),
  have runs commit their edits like the desk jobs do, and register them in desk per
  AGENTS.md rule 5.

## 2026-11-01 digest-inbox-not-sorter

- status: fixed 2026-11-01 (`digest.py` `inbox()` reads the sorter's `inbox` records from the
  last 14 days, each flagged `in_gmail_inbox`; `jobs/digest.md` says how to use the flag)
- seen: 1 Nov digest (a July email the sorter never recorded was listed; a payment app's 31 Oct
  frozen-account alert, which the sorter flagged, was left out because it had been archived)
- what: the digest took Gmail's `in:inbox` as "mail that needs Alejo", which holds mail the
  sorter never saw and misses mail it flagged that was archived since.
- class: one job's input rebuilt from a proxy instead of the other job's own output.
- fix: read the sorter's records directly; Gmail's inbox state is only an annotation.

## 2026-11-01 units-not-installed

- status: fixed 2026-11-01 (the mail-digest retirement timer is installed under `alejo`, not `agent`; it runs 4 Nov 08:30 from the clerk checkout)
- seen: 1 Nov third reply run (installing the PATH change)
- what: `desk-retire-mail-digest.{service,timer}` are in the repository but not in
  `~/.config/systemd/user/`, so the 4 Nov check that retires the old mail digest won't run.
  The deploy command copies units and reloads but never enables timers, and nothing
  compares what's installed with what's in the repository.
- class: deploys that leave the server's installed state different from the repository.
- fix: a deploy script in the repository that copies every unit, enables every timer it
  lists, and prints any installed unit with no source; deploys run it after `git pull`.

## 2026-11-01 broker-route-handoff

- status: merged into agent-credentials 2026-11-01
- seen: 1 Nov fourth reply run (Alejo added a Vercel token to `server-agents`, but the agent
  can't make it usable: `agent` has no `op`, so it can't learn the item's ID or field name;
  the deployed routes.json and `agent-broker.service` belong to `alejo`; and a reference
  guessed wrong would stop the broker from starting, taking GitHub, Slack and Clerk down
  with it.)
- what: a new secret in the vault reaches the agents only after Alejo looks up the item ID,
  edits routes.json, copies it into `~/.local/lib/agent-broker/` and restarts the broker.
- class: credential hand-offs that need several manual steps from Alejo after he has
  already put the secret in the vault, where one wrong step breaks every route.
- fix: (1) name `server-agents` items by route (`vercel`, `granola`...) and let routes
  reference items by that name, so the agent can write the route without seeing the vault;
  (2) the broker skips a route whose secret it can't read (logs it, answers 503 for that
  route) instead of refusing to start; (3) the broker reloads routes.json from the checkout
  when it changes, so an agent's committed route goes live after `git pull`. Then adding a
  service is: Alejo saves the token under the route's name, the agent does the rest.

## 2026-11-01 agent-credentials

- status: fixed 2026-11-21 (coded 9 Nov in alejoacelas/server `0f49f0b`: routes from `server-agents` items named by service with fields
  `credential`/`upstream`/`header`/`allow`/`probe`, re-listed every 5 min; a bad item answers 503
  instead of stopping the broker; `GET /_status`; `gh repo clone` refused with a hint. clerk `ad89da3`:
  the docket raises routes `/_status` reports down; agent-services.md rewritten. Source now in the
  ops repository's `server/`. Deployed: checked 21 Nov, `/_status` answers, `gh repo clone` is refused
  with the hint, and `svc` and the client wrappers are installed. Which connected Chrome holds the
  logins, the 9 Nov sighting, moved to its own open entry, 2026-11-21 chrome-logins-which-browser)
- seen: 1 Nov reply runs 1 to 5 (deleting the some-project-quick-win Vercel project; see
  vercel-logged-out and broker-route-handoff, merged here), 1 Nov sixth reply run (Alejo
  asked for the general problem to be investigated; findings below), 2 Nov reply run
  (Alejo asked to double the eggs in his Waitrose order at 07:59 UTC; no Chrome browser was
  connected because the Mac was asleep, so the change became errand `5bd3118dabf5` to retry
  when Chrome responds. Chrome-only sites are unreachable whenever the Mac sleeps.), 9 Nov reply run
  (docket entry 20, Waitrose: two Chrome browsers were connected; the one picked by default
  was logged out of Waitrose and the other was logged in, so the run had to try both.
  Nothing records which connected browser holds the logins agents rely on.)
- what: Alejo made three tries to give the agents Vercel access (a password in Personal,
  the same item moved to `server-agents`, then an API token there), and none of them
  worked. Each failed for a different reason that neither side could see:
  - Access comes through five separate paths, each with its own setup and its own way of
    failing: broker HTTP routes (a 1Password item referenced by its opaque ID in
    routes.json), broker `gh`/`gog` (Alejo's own logins, run as `alejo`), claude.ai
    connectors (`agent`'s Claude login), Alejo's Chrome (logins expire, and nothing works
    while the Mac sleeps), and Slack browser sessions (`xoxc`/`xoxd` copied by hand from
    the Mac into 1Password; they expire when Slack signs them out).
  - The agent can't check anything on the vault side, by design (`agent` has no `op`
    account and can't read the service-account token). So it can't tell whether an
    item exists, what it is called, or what its fields are.
  - What Alejo has to do to add access ("an API token, in `server-agents`, field
    `credential`, its item ID put into routes.json, copied to `~/.local/lib/agent-broker/`,
    broker restarted as `alejo`") is written only in docs he doesn't read while saving a
    login. 1Password accepts any shape, so a wrong one gives no error.
  - The broker reads every route's secret at start-up and won't start if one is missing,
    so a single bad reference takes down GitHub, Slack, Granola, Anthropic and Clerk.
  - The broker's source (`alejoacelas/server`) isn't checked out on the server. The
    clerk docs link to Mac paths, and `~/work/.retired-2026-11-01/` holds an old copy.
    `gh repo clone` through the broker fails because the broker runs git in its own empty
    folder (`/srv/agent-broker/empty`), not in the caller's.
  - Nothing reports which credentials are working. An expired Slack session or Chrome
    login is found only when a run fails on it.
- class: no single model for how a credential reaches the agents. Each service gets
  access its own way, and every way ends in manual steps that only Alejo can take, that
  he can't check, and that the agent can't verify.
- fix: one credential model, owned by the broker, with the vault as the only source:
  1. One 1Password item in `server-agents` per service, named after the service
     (`vercel`), with fields `credential`, `upstream` (e.g. `https://api.vercel.com`),
     `header` (default `Authorization: Bearer`) and optionally `allow`. The broker builds
     its routes from the vault's items and re-lists the vault every 5 minutes, so routes.json,
     copying files and restarts all go away. The upstream sits in the item, which only Alejo
     writes, so an agent can't point a secret at a host of its choosing (it could if
     routes.json were simply made agent-writable).
  2. The broker skips an item it can't use: it logs it, and that route answers 503 with
     the reason. One bad item no longer stops every route.
  3. A `GET /_status` on the broker lists each route as live, unreadable or rejected by
     the upstream (one cheap probe call), without showing any secret. The docket raises
     a route that is down, and says exactly what to save and where.
  4. When a run needs access it doesn't have, it gives Alejo the single remaining step in
     exact terms (e.g. "create a token at vercel.com/account/tokens, scope: team X; save it
     in `server-agents` as item `vercel`, field `credential`, upstream
     `https://api.vercel.com`"), and checks `/_status` itself once he replies.
  5. Prefer API tokens over browser sessions. List the services that only have browser
     sessions (Slack user reads, Chrome-only sites) in `agent-services.md` as expiring,
     each with how to refresh it, so `/_status` and the docket catch them.
  6. Check out `alejoacelas/server` read-only at `~/work/server` so runs see the broker
     and setup as they are, and point the clerk docs there instead of at Mac paths. Have
     the `gh` wrapper refuse `repo clone` with a hint to use `git clone`, which goes through
     the github route.
  Steps 1 to 3 change the broker, which runs as `alejo`. The agent can write and push
  them, but Alejo deploys them, migrates the existing items (add `upstream`, rename them
  by service) and restarts the broker once.

## 2026-11-01 no-document-tools

- status: partly fixed 2026-11-09 (shared venv `~/.local/share/tools-venv` with pypdf, python-docx,
  openpyxl, python-pptx, puremagic; `doctext` reads PDF/Office files and names a file's type;
  `tools/AGENTS.md` gives one route per type and the briefs link it; `tools/install` rebuilds it.
  `poppler-utils` and `file` still need root, so they moved to their own open entry on 21 Nov,
  2026-11-21 pdf-tools-need-root)
- seen: 1 Nov reply run (reading-collector request: the DeepMind "Organizing
  Intelligence" PDF Alejo linked)
- what: the server has no PDF tools (`pdftotext`, `file`, Python `pypdf` all missing), so
  reading a linked PDF meant building a throwaway venv in `/tmp` and installing `pypdf`.
  Exa's fetch doesn't take a page anchor, and X posts only opened through the public
  fxtwitter API.
- class: content types the agents routinely read (PDFs, Office files, X posts) with no
  standard tool on the server, so every run improvises its own.
- fix: install `poppler-utils` and `file` system-wide, and a shared tools venv
  (`pypdf`, `python-docx`, `openpyxl`) on the agents' PATH; name in the briefs the one
  route for each type (PDF: `pdftotext -f N -l N`; X: fxtwitter API or Chrome).

## 2026-11-02 unrecorded-channels

- status: fixed 2026-11-09 (Alejo asked what the solution should be now that more
  channels are reachable. Instead of filing every chat into `comms/`, generate searches them
  when it needs to: `msgs QUERY` covers the Signal archive (live since 2 Nov), the WhatsApp
  archive and Telegram live through `tg`, and the Granola, Fathom and Wispr Flow connectors hold
  calls from before 31 Oct, so no backfill is needed. The generate brief scopes every absence
  to what it searched. WhatsApp's receiver had skipped every run since its 5 Nov link: it
  checked `creds.registered`, which stays false on QR-linked devices. Now fixed. The session then
  failed to decrypt (Bad MAC) and looked like it needed a relink, but it recovered without one:
  checked 21 Nov, the archive has decrypted messages every day since 9 Nov. `link` now sets an old
  session aside. The Telegram archive is unneeded because `tg` reads it live; removed 21 Nov)
- seen: 2 Nov reply run (docket entry 3: the [name] call prep said "desk shows none of
  these as sent" and recommended sending the community organiser route; Alejo had sent all
  three on Signal), 2 Nov second reply run (docket entry 4: the [name] prep said "desk has
  no earlier call with [name]"; Granola has six, 7 Sep to 27 Oct, all from before the
  recorder's 31 Oct baseline, so none reached `comms/`)
- what: generate checked desk, which records Gmail, Slack and Granola only, and stated
  that promises weren't kept. Alejo's Signal (and WhatsApp, and anything said in person)
  is invisible to desk, so the claim, and the action built on it, were wrong.
- class: generated items assert that something didn't happen when the evidence only
  covers the channels desk records.
- fix: (1) generate words every absence as scoped to what it searched ("not in Gmail,
  Slack or Granola") and, for follow-ups on people Alejo talks to on Signal or WhatsApp,
  proposes "check, then send" instead of "send"; add that rule to the generate brief.
  (2) Give desk read access to the other channels: Signal is set up this run (signal-cli
  as a linked device, archived to `~/.local/share/signal-archive/`; waits on Alejo
  scanning the link code), and once linked, record.py files Signal conversations into
  `comms/` like Slack DMs. Linked devices only get messages from linking on, so October's
  messages stay out of reach. WhatsApp and Telegram readers were added the same day
  (`~/work/clerk/whatsapp/`, `~/work/clerk/telegram/`), also waiting on Alejo linking;
  record.py should file them too. (3) Backfill Granola: run `calls.py <id> --force
  --no-share` for each Granola call before 31 Oct that isn't in `comms/`, or at least have
  generate search Granola for earlier calls with a person before saying there are none.

## 2026-11-02 declined-events-prepped

- status: fixed 2026-11-02 (Alejo asked for it in his reply to entry 4)
- seen: 2 Nov reply run (docket entry 4: generate prepped the Tue 3 Nov call with [name],
  which Alejo had declined; the 27 Oct call had moved them to every 3 weeks)
- what: `calendar_two_days` passed events without Alejo's response, so declined calls
  looked like calls he'd attend, and nothing compared the cadence agreed on a call with
  the recurring series on the calendar.
- class: calendar events read without Alejo's RSVP, and meeting agreements made on calls
  never checked against the calendar.
- fix: generate.py drops events Alejo declined (he attends every other one, answered or
  not) and passes `my_response`; the generate brief discards prep for calls no longer on
  the calendar and checks the last call's agreed cadence before prepping; the call brief
  writes any agreed next date or cadence into the summary, compares it with the next 8
  weeks of calendar and DMs the RSVP changes as questions; the mail rules treat a declined
  call like a cancelled one.


## 2026-11-02 chrome-actions-denied

- status: fixed 2026-11-09 (email replies were already quoted into task.md since 5 Nov `5d9e643`;
  now what Alejo types on an errand's digest-page topic is quoted verbatim too, by
  `alejo_replies.py` from runs/*.json, so later timed runs carry his words in the prompt)
- seen: 2 Nov 15:30 errands run (errand `5bd3118dabf5`, Waitrose eggs: Alejo replied "fill
  it with the usual things + tomatoes and bell peppers" by email; the click on "Add all
  items to trolley" in his Weekly staples list was denied by Claude Code's auto-mode
  classifier as an "Unrequested Commit in a Connected App")
- what: errands run with `--dangerously-skip-permissions`, yet a permission classifier still
  judges each Chrome action, and it rejected one Alejo had asked for. The errand's
  `task.md` only authorized changing the egg quantity; his wider go-ahead lived in an email
  reply, which the classifier apparently doesn't count as the user asking.
- class: authority that grows during an errand (Alejo's later replies) isn't visible to the
  permission layer, so runs stall on steps Alejo already approved.
- fix: when Alejo widens an errand, record it in `task.md` under "Authorized by Alejo"
  through a route the classifier treats as his (the digest page's instruction, which starts
  the run with his words as the prompt), or have run.sh pass his latest instruction in the
  prompt. Otherwise ask in the errand email for him to send wider changes from the digest
  page.

## 2026-11-05 desk-deletions-stick

- status: open
- seen: 5 Nov reply run (docket entry 1, [org] exit: Alejo asked to delete everything
  the assessment pipeline used before he confirms deletion to [name] in writing)
- what: the run removed the 17 interview calls from `desk/comms/2026-10/`, but the job
  then committed only `generated/`, `requested/`, `sent/` and `people/`, so the deletion of
  `comms/` files was never committed. (Since 20 Nov every job commits all of desk, see
  partial-commits-block-desk, so a removal is now committed; the rest stands.) Every earlier
  commit still holds the transcripts,
  locally and on GitHub (`alejoacelas/desk`). Agent session logs in
  `~/.claude/projects/` also keep copies of what runs read. Nothing on the server can
  actually forget a client's data.
- class: client data that must be deletable on request (end of engagement, confidentiality,
  a person asking) has no deletion path through desk, its git history or the agents' logs.
- fix: add a `forget` step to the pipeline: given paths or a project slug, remove the files,
  commit the removal (any folder), rewrite desk's history with `git filter-repo` and
  force-push, prune session logs that mention them, and write a dated note listing what
  was removed. The history rewrite and force-push need Alejo's approval each time.

## 2026-11-06 pages-cant-save

- status: fixed 2026-11-09 (clerk `c5369c1`: `/o?p=<item folder>/page.html&run=1` runs a page with a
  nonce CSP, and `&answers=1` POSTs save `answers.json` beside it, committed and pushed;
  review-page skill updated in alejoacelas/dotfiles `cdfcd53`)
- seen: 6 Nov reply run (call-reply practice page: Alejo writes replies on the page, and
  they have to reach desk so agents can follow up)
- what: the /o server shows `.html` files as source and serves `raw=1` as text in a
  sandbox, on purpose, so an interactive page in desk can't run there; opened from the
  Mac's clone it runs, but as `file://` it can't POST to /o. The page keeps answers in the
  browser's storage and exports Markdown that Alejo pastes into `answers.md` through /o.
  The 4 Nov [name] review page went to a claude.ai artifact for the same reason.
- class: review and practice pages (review-page skill) have no host that both runs them and
  saves what Alejo enters back into desk, so each run picks a different workaround.
- fix: let /o serve `.html` files under `desk/requested/` and `desk/generated/` as pages,
  with a nonce CSP and `connect-src 'self'`, and accept POSTs from them to a sibling
  `answers.json` (Alejo's tailnet login only, as saves already are). The review-page skill
  then says: put the page in the item folder and link it on /o.

## 2026-11-09 docket-fields-cut-at-hash

- status: fixed 2026-11-09 (clerk `d9bf9a3`: `check_frontmatter` double-quotes any top-level value
  holding ` #` after each generation and reply run, then commits; the generate brief says to quote
  such values; the 9 desk items affected were quoted in this run)
- seen: 9 Nov docket run (six items reached the docket with `why:`/`next:` cut, e.g. "On 5 Nov you
  asked in", because the text went on "#too-much-ai"; the entries had to be rebuilt by opening each
  file. The same run had Bash denied, so the errand and forward folders were read file by file: the
  docket runs with restricted access on purpose, so that part is left as is.)
- what: YAML reads ` #` in an unquoted value as the start of a comment, so the value parses, cut
  short, with no error. `check_frontmatter` only catches YAML that fails to parse.
- class: frontmatter agents write by hand that parses but means something else.
- fix: quote such values when writing items, and repair the ones that slip through after each run.

## 2026-11-09 shared-checkout-pulls

- status: fixed 2026-11-10 (briefs pull with `--autostash`; reply.md gives parallel forks a `git worktree` of clerk each, since Agent `isolation: worktree` would copy desk)
- seen: 9 Nov reply run (three forks of the run edited `~/work/clerk` at once; `git pull --rebase -q`
  as the brief says refused with "You have unstaged changes" whenever another fork had edits in
  progress, and every push needed `--autostash`)
- what: runs that work in parallel share one working tree, so one run's unfinished edits block
  another's pull, and an autostash could mix them up.
- class: parallel agents committing in the same checkout.
- fix: briefs say `git pull --rebase --autostash -q`, and parallel work on clerk goes in a
  `git worktree` per fork (Agent `isolation: worktree`).


## 2026-11-09 gh-api-hangs

- status: fixed 2026-11-10 (cause: the client wrapper read stdin to the end whenever it wasn't a TTY, and an agent's shell leaves stdin as a pipe that never closes, so any call without `</dev/null` hung; large `-f` values work. `client.py` in the server repo (`b9496e0`, installed as `agent`'s `gh`, `gog`, `tg`) now forwards stdin only when it is a file or has data and times out after `AGENT_BROKER_TIMEOUT` s (120) with a message; agent-services.md gives the contents-API route. The broker has run with its 9 Nov `gh repo clone` refusal since its 18 Nov restart: checked 21 Nov, it refuses with the hint)
- seen: 9 Nov reply run (docket entry 20, updating the weekly-groceries README: `gh repo clone`
  failed with "could not create work tree dir: Permission denied" in every directory tried; a
  `gh api ... -H "Accept: application/vnd.github.raw"` GET that had worked minutes earlier hung for
  over 2 minutes; `gh api -X PUT ... -f content=<base64>` hung until killed by `timeout`. What
  worked: `--input` with the body in `/srv/agent-share`.)
- what: the broker's `gh` wrapper runs gh as alejo, so anything gh writes locally (clone) fails,
  and some calls hang with no output or error instead of failing. The only hint that file
  arguments must be in `/srv/agent-share` comes from an error message once you try `--input`.
- class: broker-wrapped CLIs that hang or fail silently on calls the wrapper doesn't support.
- fix: the wrapper puts a timeout on every call and fails with a message naming the
  unsupported form (local writes, large `-f` values); `docs/agent-services.md` gives the GitHub
  route for editing a file (contents API with `--input` from `/srv/agent-share`).

## 2026-11-10 stale-next

- status: fixed 2026-11-10 (the morning generate pass gets `open_items`, every open generated item, and generate.md step 6 tells it to rewrite or close any whose date, event or channel has passed)
- seen: 10 Nov docket (the [org] item still said "send the [org] reply today, the last day you@work.example works" six days later; the [name] item still proposed a Slack reply on a channel gone since 5 Nov; the [name] call prep stayed open after the 9 Nov call)
- what: generate revises an item only when a new conversation touches it, so an item whose `next:` hangs on a date, call or channel stays as written after that passes, and the docket run has to work out by hand what still applies.
- class: generated items aren't refreshed when their event or channel passes.
- fix: each morning, hand the generation run every open item and have it update or close those whose dated `next:`, event or channel has passed.

## 2026-11-11 invoice-render-mac-only

- status: fixed 2026-11-16: `tools/invoice` renders invoices on the server from
  `~/.local/share/invoices/` (bank details from <id>, per-client profiles and
  numbering, ledger), replacing contractor-invoice-skill at Alejo's request ("not a skill,
  doesn't need to run from my mac"). The Mac's `.invoice-data/` is no longer the source.
  16 Nov docket page (entry 16): the data moved into git at `tools/invoices/` (Alejo: "I see
  no reason not to git commit the bank details if we're on a private repo"), and each render
  commits and pushes the new number, so any checkout shares one series.
- seen: 11 Nov reply run (docket entry 3, [name]'s session-1 invoice); Alejo flagged the missing PDF from the docket page the same day, so the gap was not visible enough in the first answer; 16 Nov docket page (entry 2; the 11 Nov draft had also disappeared from Gmail)
- what: the invoice reply could only be drafted without its PDF. contractor-invoice-skill
  needs the `.invoice-data/` (bank details, invoice numbering) that lives only on the Mac,
  so the server can't render the PDF, and the draft waits on Alejo rendering and attaching it.
- class: recurring paperwork whose inputs live only on one machine, so the agent stops one
  step short of a complete draft.
- fix: put the invoice data where the server can read it (an `agent`-readable file, or a
  broker route to the 1Password item holding it), let the server render the PDF, and
  attach it to the Gmail draft; keep the next invoice number in that same file so both
  machines share one series.

## 2026-11-17 alejo-services-out-of-reach

- status: fixed 2026-11-18 (broker route, not sudoers: the broker's `svc` command runs fixed
  `systemctl --user status|restart` and `journalctl --user` calls on every `alejo` unit agents
  maintain, and reads `~/.local/state/telegram-bots/`; ops commit fbcad6f, listed in
  `docs/agent-services.md`; broker restarted with it 18 Nov and checked from `agent`)
- seen: 17 Nov reply run (docket page message on the Telegram bots losing messages)
- what: the Telegram bots run as `alejo` (`telegram-bot@mood/plan/telos`, state in alejo's
  `~/.local/state/telegram-bots/`). As `agent` the run could not read their journal, job
  state or inbox to confirm which jobs died, and can't restart them after pushing a fix, so
  diagnosis went through Alejo's Telegram history (`tg read`) and the fix waits on him
  restarting by hand.
- class: services Alejo asks the agents to maintain that run under his own user, so the
  agents can change their code but can't observe or deploy them.
- fix: a narrow sudoers rule for `agent` (`systemctl --user` status/restart and
  `journalctl --user` for `telegram-bot@*` as alejo, plus read access to
  `~/.local/state/telegram-bots/`), or a broker route that does the same; list it in
  `docs/agent-services.md`.

## 2026-11-17 linked-items-stay-open

- status: fixed 2026-11-18 (record.py `close_linked`; generate.md rule 8)
- seen: 18 Nov docket (entry 18: the [name] invoice draft item still open)
- what: the [name] goal-and-invoice todo closed on 17 Nov with evidence that the invoice went
  out in a new email (thread <id>). The invoice draft item it links to stayed
  open, because the server closes an item waiting for a send only when a message appears in
  its own `send_thread:` (<id>), so the docket offered a draft that would have
  billed [name] twice.
- class: several items about one task, where closing one as done doesn't close the others.
- fix: the record job closes every open item waiting for a send (`drafted:` + `send_thread:`)
  that a todo closed as done with `done_evidence:` links to, or that links to it, unless the
  draft is newer than the todo's close; the generate brief closes unlinked items the
  evidence covers and tells Alejo the leftover draft is still in its thread.

## 2026-11-20 partial-commits-block-desk

- status: fixed 2026-11-20 (call runs commit every folder; a job that can't pull or push desk
  runs the repair agent, `desk-pipeline/jobs/repair.md`, and goes on; page actions go back to
  `queued` when desk can't be pulled)
- seen: 20 Nov 13:20 call run ([name]): it closed
  `desk/generated/2026-11/2026-11-19-some-person-call-prep.md`, the job committed only `comms/`
  and `people/`, and from then until 19:45 every record, generate, call and reply run failed
  with "cannot pull with rebase: You have unstaged changes"; two later calls weren't filed and
  12 docket page actions stayed `running`. The same error ran from 2 to 5 Nov.
- what: a job whose agent can edit any desk folder committed only the folders it expected, so
  one leftover change to a tracked file blocked every job's `git pull --rebase` until someone
  committed it by hand.
- class: one shared clone where any job's uncommitted file stops all the others.
- fix: agent runs commit every folder; when the clone still can't sync, an agent inspects
  it, commits or resolves, records what it did here and the job continues.

## 2026-11-20 xai-no-route

- status: fixed 2026-12-03 (item `xai` saved in `server-agents` on 1 Dec, reusing key `<item>`; `/_status` shows `xai` live. An `openrouter` route was added on 3 Dec the same way; both have rows in `docs/agent-services.md`)
- seen: 20 Nov reply run (docket entry 24: "use xai credits to search for tweets that are
  similar to these I bookmarked")
- what: Alejo has xAI credits, but the broker has no `xai` route and
  `docs/agent-services.md` had no xAI row, so the run could write the bookmark search but
  not run it. The row was added the same day, marked not set up yet; on 21 Nov `/_status`
  still lists no `xai` route.
- class: services Alejo pays for and expects agents to use, with no route the agents can
  reach.
- fix: Alejo saves an xAI API key in `server-agents` as item `xai` (fields in
  `docs/agent-services.md`, "Adding a broker route"); list every paid API he expects agents
  to use in `docs/agent-services.md`, with a row marked "no route yet" until the item exists,
  so the docket raises it before a run needs it.

## 2026-11-20 slash-box-keyboard-only

- status: fixed 2026-11-23 (clerk `3e755ba`: "/ message" tap target in the count line, tappable undo and hint keys; `tests/test_touch_equivalents.py` fails on any key without a touch equivalent)
- seen: 20 Nov reply run (building / follow-ups on the docket page)
- what: the / message box, and the answers strip inside it, open only with the `/` key, so on
  the phone Alejo can't send a request or follow up on an answer from the page.
- class: docket page features reachable only by keyboard, on a page he mostly reads on the phone.
- fix: a small touch target for / (e.g. in the count line), and a check in the page tests
  that every keyboard action has a touch equivalent.

## 2026-11-20 mac-dotfiles-not-pulled

- status: fixed 2026-11-23 (dotfiles `3f1dc0d`: the hourly day-timeline `publish` runs `bin/pull-agent-repos` first, fast-forwarding dotfiles and `~/best/systems/clerk`; failures go to day-timeline.log. Takes effect after one manual pull on the Mac. Changed plists still need `bin/install.sh`)
- seen: 20 Nov reply run (Chrome history export for desk `links/`: dotfiles `d608056`
  changes the Mac's day-timeline `publish`, but it only runs once Alejo pulls)
- what: the Mac's launchd jobs run scripts from `~/best/systems/dotfiles`, and nothing pulls
  that checkout on the Mac, so a server-side fix to a Mac script waits on Alejo running
  `git pull` by hand.
- class: code the server agents maintain that runs on the Mac without a deploy path.
- fix: have the existing hourly day-timeline launchd job (or a small separate one) run
  `git -C ~/best/systems/dotfiles pull --ff-only -q` first, so pushed changes reach the Mac
  within the hour; log failures to the job's log.

## 2026-11-20 page-saves-are-commits

- status: fixed 2026-11-23 (clerk `f00343c`, desk `e7a57eb`: implicit events go to `page-events/<item>.jsonl`; answers.json commits only grades, picks and comments; `readings.py taste` reads both)
- seen: 20 Nov reply run (AI uplift readings page, docket entry 24)
- what: item pages save to `answers.json` beside the page, and every save is a desk commit
  and push. The readings page tracks dwell and scrolling, so it saves about once a minute
  while Alejo reads, which floods desk history and adds pulls that can collide with jobs.
- class: implicit signals (time on page, views) stored with the same path as explicit
  answers.
- fix: item pages write implicit events to an append-only log outside git
  (`~/.local/share/desk-pipeline/page-events/<item>.jsonl`), commit only grades and
  comments, and give `readings.py taste` both sources.

## 2026-11-21 broker-down-blocks-desk-sync

- status: fixed 2026-11-23 (clerk `8af7b89`: a sync failing on a broker connection error waits for `/_status` about 2.5 min, then raises one alert instead of a repair; the 21 Nov "all commands denied" was one compound command touching the snapshot folder, the repair brief now says one command per call. Left for Alejo: `Restart=always` in agent-broker.service)
- seen: 21 Nov 11:30 record couldn't pull or push `/home/agent/best/systems/desk`. NOT repaired, its jobs stay blocked: Nothing in the clone needed repair, and I changed nothing. The status passed to me shows main level with origin/main at c2f77ea, with no changed or untracked files and no rebase or merge in progress. The record job failed because nothing was answering at the broker's GitHub address (127.0.0.1:8790: connection refused), not because of anything in the clone. I could not run git: every shell command was denied in this run, so I could neither run `git pull --rebase` and `git push` to check the connection is back, nor look inside the snapshot folder. I read the frictions log, and no open entry covers this. Needs Alejo: Check that agent-broker.service is running (`systemctl --user status agent-broker` as alejo) and restart it if it isn't. Once it answers on 127.0.0.1:8790 the record job should sync without any change to the clone. Also decide whether repair runs should be allowed to run git, since this one couldn't. (what was there before the repair: `/home/agent/.local/share/desk-pipeline/repairs/20261121T113030692610Z-desk`)
- what: Probably the agent broker (agent-broker.service, which runs as alejo and serves desk's git remote on port 8790) was stopped, restarting or crashed at 11:30 UTC on 21 Nov. That is a guess: I couldn't check its status. The clone itself was clean. (Checked later on 21 Nov: the running broker started at 11:29:45 UTC, so this was its restart, and it answers `/_status` again.)
- class: A broker outage looks like a broken clone: a network failure on the git remote starts the repair agent, which can only fix git state.
- fix: Before starting the repair agent, the job should check whether the failure is a connection error to 127.0.0.1:8790, or check the broker's `GET /_status`. If the broker is down, it should retry with a backoff and then report that the broker is down, instead of running a repair. The broker's systemd unit should also have `Restart=always`, and the docket should raise it when it is down. Separately, the repair run had git denied (Bash blocked in don't-ask mode), so it can't do its job even when the clone really is broken. Its permissions should allow `git` in the desk clone.

## 2026-11-21 pdf-tools-need-root

- status: fixed 2026-11-21 (installed as alejo; added to bootstrap.sh)
- seen: 1 Nov reply run (see no-document-tools, which fixed the rest); 21 Nov log review
  (`command -v pdftotext file` on the server finds neither)
- what: `poppler-utils` (`pdftotext`) and `file` are still not installed. `doctext` falls back
  to pypdf, without `pdftotext -layout`, and `doctext --type` relies on puremagic alone.
  Installing them needs root, and `agent` has no sudo.
- class: system packages the agents need that only Alejo can install.
- fix: Alejo runs `ssh agent-server 'sudo apt-get install -y poppler-utils file'`, and the
  same two packages go into `server/server/bootstrap.sh`'s `apt-get install` line so a
  rebuilt server has them.

## 2026-11-21 chrome-logins-which-browser

- status: fixed 2026-11-24 (Alejo on the 2026-11-24 docket, entry 28: Waitrose is signed in only on his main Mac; the other browser is his other Mac's. The main Mac's is "Browser 1", deviceId `<id>`, checked signed in to Waitrose that day. Named in the agent-services row, the Waitrose source brief, reply.md, mail/agent-brief.md and mail/jobs/errands.md, which now select it first. The extension names are still "Browser 1/2"; renaming them is optional)
- seen: 9 Nov reply run (docket entry 20, Waitrose: two Chrome browsers were connected; the
  default one was logged out of Waitrose and the other was logged in, so the run had to try
  both); split out of agent-credentials on 21 Nov
- what: runs reach shops and accounts with no API (Waitrose, EE, banks) through whichever
  of Alejo's Chrome browsers is connected, and nothing says which one holds the logins he
  keeps for them.
- class: a route in `docs/agent-services.md` that names a kind of access ("Alejo's Chrome")
  but not the one place it works.
- fix: Alejo says which Chrome (machine and profile) is the one he keeps logged in for the
  agents; its name goes into the "Shops and accounts with no API" row, and runs select that
  browser first.

## 2026-11-23 mail-decision-per-thread

- status: fixed 2026-11-23 (clerk `d4867c0`: page and reply decisions record title and sender; the docket gets `mail_decided` for 30 days and leaves out new threads on a decided matter without a new deadline or ask; the reply run adds `standing.md` rules unasked for matters that keep mailing)
- seen: 23 Nov reply run (2026-11-22 docket entry 1). Alejo said on 19 Nov he wanted to cancel
  Freedom, and marked the Freedom entry done on 18 and 20 Nov, yet the 22 Nov final
  notice came back as part of entry 1, because it was a new thread.
- what: a skip or done on a mail entry is stored per thread (`page-decisions.json`, `mail:<id>`),
  and a decision told to the reply run reaches neither the sorter nor the docket. Every new
  reminder from the same sender about the same matter goes back into the inbox and onto the docket.
- class: Alejo's decisions on a mail matter don't carry to later mail about the same matter.
- fix: when the reply run applies a skip, done or drop on a mail entry whose matter will keep
  mailing (billing reminders, renewals, chasers), it adds a `standing.md` entry archiving later
  mail on it, as this run did for Freedom; and the docket brief gets the titles of mail entries
  decided in the last 30 days and leaves out new threads on the same matter unless they add a
  new deadline or ask.

## 2026-11-23 session-loops-invisible

- status: fixed 2026-11-24 (Alejo pressed go on the 2026-11-24 docket, entry 29; clerk `6be44e4`, dotfiles `6dfa80a`: watches are folders in `~/.local/share/gmail-review/watches/<id>/` (`task.md`, `log.md`) that the errands timer runs when due (`mail/jobs/watches.py`); the docket's count line links a Running list of watches and timers, and a watch that errors, misses a run or needs Alejo becomes a Fixes entry; the queue skill, reply.md and the mail agent brief turn "keep doing X" into a watch. First watch `a13ef1fadebc`: adds reactors to the 4 Dec sandboxes message to that invite, daily until 4 Dec. Left: the older queue skill copy in `~/work/share/agent-desk/skills/queue/` wasn't updated)
- seen: 23 Nov page-action run (2026-11-23 docket entry 6). Alejo had asked a Claude session to keep
  adding people who react to the 4 Dec sandbox message to that invite in the background. At 12:55 the
  invite still had no guests and was last changed 22 Nov 12:46, though [name] and [name]
  had reacted :lock:. Nothing on the server (systemd timers, crontab, errands, processes) was
  doing it, and the server can't see Mac sessions (the day skill found no focus or sessions today).
- what: recurring work Alejo starts from a session (`/loop`, a session cron, "keep doing X in the
  background") lives only in that session. It stops silently when the session ends or the Mac
  sleeps, and no run, docket or other session can tell it exists, whether it last ran, or that it died.
- class: recurring processes have no shared registry, so nobody can see them, check on them, or notice
  when they stop.
- fix: one registry of everything recurring, on the server: the systemd timers, mail errands and
  `standing.md` rules already there, plus "watches", errand-like folders (`task.md`: what to check,
  how often, what it may do, when it ends; `log.md`: each run's result) that the errands timer runs.
  A "keep doing X in the background" request becomes a watch, not a session loop; the queue skill and
  session briefs say so. The docket gets a short "Running" section from the registry: each watch's last
  run and result, flagging any that missed a run or errored. Optional: a Mac hook on CronCreate or
  `/loop` that writes the loop to the registry so the docket can at least list it.

## 2026-11-23 docket-shift-s-snooze

- status: fixed 2026-11-24 (Alejo pressed go on the 2026-11-24 docket, entry 30; clerk `8a151c6`: `tests/test_keys_browser.py` presses every listed key, `S` with left and right Shift, Caps Lock and Caps Lock+Shift. No cause for right Shift+S in the page; the test found Caps Lock+Shift sending `s` and snoozing instead of opening the picker on Windows and Linux, now fixed. Key trace: Hyper menu then `K`, or `?keys=debug`; `?keys=off` ends it. Waits on a trace from Alejo if right Shift+S fails again)
- seen: 23 Nov page-action run. Alejo on the docket page: "for some reason right shift + s didn't work to
  snooze to a custom date on the docket". Reading `desk-pipeline/docket.html`, `S` reaches
  `handleDocketKey`'s `case "S"` and `startDate()` opens the picker inside the focused entry, so the cause
  isn't visible from the code; not reproduced in a browser in this run.
- what: a page key silently does nothing for Alejo, and nothing records which keys the page received, so
  the run that hears about it can only guess (a Mac key remap of right Shift, the Hyper-key options
  handler swallowing it, Caps Lock, focus in another element).
- class: the docket page's keys have no test in a real browser and no trace of what fired, so a broken key
  is invisible until Alejo notices it.
- fix: a browser test (headless Chrome) that presses every key listed on the page, including `S` with each
  Shift, and checks the effect (picker shown, action recorded); and a debug toggle on the page that shows
  each keydown it gets (`key`, `code`, modifiers) and which handler took it, so Alejo can show what right
  Shift + S sends. Fix the cause once the trace shows it.

## 2026-11-23 docket-blind-to-chats

- status: fixed 2026-11-23 (Alejo asked on the docket page why entry 26 wasn't caught; clerk
  `6468615`: the docket job may now run `tools/msgs`, and its brief has it search the person
  before a mail entry proposes a reply or says they're waiting)
- seen: 23 Nov docket entry 26 ([name] asked by email on 10 Nov whether Alejo uses WhatsApp; he
  answered her on WhatsApp at 21:48 that night, and the docket still said she'd waited since 10 Nov)
- what: the WhatsApp archive had the reply, but the docket job runs with Read, Glob and Grep only,
  so it couldn't search it, and the sorter's reason ("asks whether you use WhatsApp") stood.
- class: read-only jobs that judge whether someone is still waiting see only mail and desk, not
  the chat channels where Alejo often answers.
- fix: let read-only jobs run `msgs` (read only) and have their briefs search it before saying
  someone is waiting; the generate brief already does this.

## 2026-11-24 docket-run-tools-not-granted

- status: fixed 2026-11-24 (Alejo pressed go on the 2026-11-24 docket, entry 31; clerk: `lib.py` `MSGS_READ` and `GMAIL_READ`, the docket job grants both; `jobs/docket.md` lists its exact tools and says to run `msgs` alone, never chained; `tests/test_job_grants.py` fails when the docket brief names a tool its run doesn't grant)
- seen: 24 Nov docket run (08:00). docket-blind-to-chats had been marked fixed on 23 Nov, yet the run's
  permission denials were a compound `cat … ; ls …` Bash command and `mcp__claude_ai_Gmail__search_threads`
  (checking [name], [org] and [name]). So the [name] and [org] entries went out unchecked.
- what: the docket job runs in dontAsk mode with an allowlist. `msgs` was allowed only as a command of its
  own, the brief didn't say so, and Gmail reads weren't allowed at all, though the brief asks it to judge
  whether Alejo already acted on archived threads.
- class: a brief tells a restricted run to use a tool its permissions don't grant, so the fix looks done and
  the run silently goes without.
- fix: grant read-only Gmail and `msgs` to the docket job, state the run's exact tools in its brief, and test
  that every tool the brief names is granted.

## 2026-11-24 unparsable-frontmatter

- status: fixed 2026-11-25 (the listed file's said: value is quoted and parses; no other desk file fails to parse. If it recurs, the pipeline's check opens a new entry and agents should write frontmatter through `write_item`)
- seen: 24 Nov generation run: `desk/generated/2026-11/2026-11-24-some-person-overcommitment-homework.md` (mapping values are not allowed here)
- what: these desk files have frontmatter that isn't valid YAML, usually an unquoted
  value containing `: `. The pipeline reads such a file as having no frontmatter, so
  the item loses `closed:`, `why:`, `next:` and the rest without any error.
- class: agents writing YAML by hand with nothing checking it.
- fix: quote the broken values in each file listed; if this recurs, have agents write
  frontmatter through `write_item` (or a small CLI around it) instead of by hand.

## 2026-11-26 watch-send-gated

- status: fixed 2026-11-27: Alejo, 27 Nov docket entry 6: "this should need no approval from me. I already explicitly requested that we do this. change the system so that tha's the case". Recurring work that sends is now a recurring deputy request filed with `by: deputy`, not a watch (`mail/agent-brief.md` Watches, `desk-pipeline/jobs/reply.md`); his request is the approval and one `r` on the page starts it. The agent user still can't send: `agent` starting deputy runs on its own is what the runner forbids, so that one keypress stays. Watch a13ef1fadebc made read-only.
- seen: 26 Nov 12:30 errands run, watch `a13ef1fadebc`. [name] reacted :lock: to the sandboxes
  message; adding him to the 4 Dec invite (Calendar `update_event`, `addedAttendees`) was refused by
  `/etc/claude-code/send_gate.py`, because adding a guest emails them an invitation and only deputy runs
  send to other people. Alejo approved exactly this action for this watch on the 24 Nov docket (entry 29).
- what: the watch was built to send Google invitations, but watches run inside the errands job, which the
  send gate keeps from sending to anyone. Every new reactor until 4 Dec will hit the same refusal.
- class: a watch or errand whose authorized action sends to other people runs in a job that can't send,
  so the authorization recorded in `task.md` never takes effect.
- fix: decide where sending watches run: either run watches whose `task.md` authorizes sending as a deputy
  run (the deputy user, gated by Alejo's approval at creation), or have the reply run that creates a watch
  refuse to create one whose action sends, and make it a docket entry instead. Until then, this watch
  raises each new reactor for Alejo to add by hand.

## 2026-11-27 page-tests-not-runnable-on-server

- status: fixed 2026-11-28 (docket 28 Nov entry 13: `uv` installed for `agent` in `~/.local/bin`; `desk-pipeline/tests/run_browser_tests.sh` runs every browser test and exits non-zero naming the missing tool when uv or a launchable browser is absent; clerk `AGENTS.md` says page edits run it before committing. Its first run found two failures, both fixed: the Recurring view threw on render before its sources loaded, and the options test assumed a Mac for Papyrus links)
- seen: 27 Nov reply run (docket message: Enter after an instruction should keep the focus on that entry).
  The change to `docket.html` and its assertion in `tests/test_keys_browser.py` were committed after only
  a JavaScript syntax check: the agent server has neither `uv` nor Playwright, and the page tests say
  "Run with uv run tests/<test>.py".
- what: reply runs that change the docket page can't run its browser tests where they run, so a broken key
  reaches Alejo before any test does.
- class: tests the pipeline relies on that need tools only some machines have, with nothing saying where
  they run.
- fix: install `uv` for `agent` on the server (the tests' inline script metadata then fetches Playwright and
  headless Chromium), say in `desk-pipeline/AGENTS.md` that page edits run the browser tests before
  committing, and have `tests/` fail loudly, not skip, when a required tool is missing.

## 2026-11-27 sorter-timestamp-search

- status: fixed 2026-11-27 (this run: `sort.md` searches `newer_than:<N>h` and filters by time, checks `in:inbox has:nouserlabels`, and leaves `state.json` alone when a search fails; `run.sh`'s pre-check also runs a sort when an unlabelled inbox thread exists; `last_sorted` rewound to 13:46 and five missed threads sorted)
- seen: 27 Nov reply run (docket message: the email sorting isn't running every 15 minutes). The timer fired
  every 15 minutes, but five threads from 14:55 to 16:56 sat unsorted in the inbox. The 13:47 sort had noted
  that `after:<last_sorted minus 600>` came back empty and worked around it once with `newer_than:1d`.
- what: the Gmail connector reads `after:` only as a date, so the sorter's `after:<unix time>` search always
  returned nothing. Each run still wrote `state.json`, moving `last_sorted` past mail it never saw, and the
  shell pre-check (which uses gog, where the timestamp works) then reported "no new inbox mail" on every tick.
- class: a job that advances its own checkpoint after a search that silently returns nothing, and a tool
  whose query syntax differs from another tool used for the same check.
- fix: as above. Checkpoints move only after a search that worked, and a second check (unlabelled inbox
  mail) catches anything a checkpoint skipped.

## 2026-11-28 gmail-draft-attachment-by-reference

- status: fixed 2026-12-01 (Alejo pressed go on the 2026-12-01 docket, entry 19. Tested from the server: `gog -a you@example.com gmail drafts create --attach /srv/agent-share/<task>/<file>` makes a draft with the file attached, and `drafts update` with `--subject`, `--body` and every `--attach` replaces the attachments; paths outside `/srv/agent-share` are refused; the test draft was deleted. The route is in the Google row of `docs/agent-services.md`, in the mail brief's drafting rule and in `desk-pipeline/jobs/reply.md` rule 3. The connector's `create_draft` file references were not retried)
- seen: 28 Nov reply run (docket entry 1, a form for an official body). The signed form
  (1 MB PDF) was downloaded from Gmail with `download_gmail_attachment` into the session's
  `tool-results/` folder; `create_draft` refused the `sha256:<hash>:<path>` file reference to it
  ("does not exist or can't be attached by reference from here"), though the file and hash were right.
  The draft went out without the attachment, and Alejo has to attach it by hand.
- what: drafts that should carry a file the agent has on disk (a signed form, an invoice PDF) can't get
  it attached, so a send needs a manual step.
- class: Gmail drafts with attachments made on the server; see also invoice-render-mac-only.
- fix: find which paths the connector's file references accept (try `/srv/agent-share`), or make such
  drafts with `gog gmail` through the broker with `--attach` from `/srv/agent-share`; write the working
  route in `docs/agent-services.md` and in the mail brief's drafting section.

## 2026-11-28 bb-cli-not-connected-on-server

- status: fixed 2026-12-01 (2026-12-01 docket entry 20)
- seen: 28 Nov reply run (docket entry 11, open an entry as a BB thread). `bb thread create --help` works, but
  any call that needs the BB server answers "bb is not running at http://127.0.0.1:38886 — open the bb app".
  The CLI is installed under `~/.bb-machines/host.example`, so the server is a BB machine, yet nothing on
  it can start or list threads.
- what: work that should start a BB thread from the server (the docket's `w`, queued items) can't, and a
  reply run can't test it.
- class: a tool installed for the agents whose server or login isn't reachable from where they run, with no
  doc saying how it should connect.
- fix: find how a BB machine's CLI reaches the BB server (a local daemon on the agent server, or a remote
  URL in its settings), make it connect as `agent`, and record the route in `docs/agent-services.md`.
- done: the server is enrolled as BB machine `agent-server` on BB Connect (`https://host.example`); its
  daemon connects whenever the Mac is awake. The CLI failed for two reasons: the launcher sends it to
  `127.0.0.1:38886`, and with `BB_SERVER_URL` set it still got 401 because bb 0.50.1 never sends the
  config's `serverHeaders` (the gate credential). `tools/bb-connect/bb` sets the URL and preloads a fetch
  patch that adds the header to that origin only; `tools/install` links it as `~/.local/bin/bb`. Route
  recorded in `docs/agent-services.md` (BB row).

## 2026-12-01 chrome-login-expired-unseen

- status: fixed 2026-12-02 (docket entry 21: sources name their Chrome login in `chrome_login:`; watch
  `b7c41e09d2f3` opens each the evening before its run and logs `NEEDS ALEJO: sign in to <site>`, which the
  docket raises; agent-services.md says so)
- seen: 1 Dec reply run (2026-12-01 docket entry 17, Waitrose weekly order). The main Mac's Chrome
  ("Browser 1") answered, but Waitrose had signed it out: opening the trolley went to the sign-in
  page, so nothing was added and no slot was booked. On 24 Nov the same browser was checked as signed in.
- what: a run that depends on a Chrome login finds out only when it starts that the session has
  expired, and then stops on a step only Alejo can take, after he has already approved the work.
- class: browser logins the agents rely on (Waitrose, and the rest of the "Shops and accounts with no
  API" row) expire silently; nothing checks them ahead of the run that needs them.
- fix: a light check before each such run is due (for Waitrose, the Thursday evening before the Friday
  ask) that opens the site's account page in the main Mac's Chrome and raises a docket entry "sign in
  to <site> in Chrome" when it lands on a sign-in page; and Alejo ticks "keep me signed in" when he
  signs in, where the site offers it.

## 2026-12-02 chrome-tab-handoff-lost

- status: fixed 2026-12-04 (4 Dec docket entry 35: the Chrome row of `docs/capabilities.md` says a run that leaves
  a tab for Alejo writes `tab:` and `tab_filled:` into its item or errand log, and a later run reopens from them and
  tells him to close the older tab; `mail/jobs/errands.md` (BLOCKED) and the Waitrose source point to it)
- seen: 2 Dec reply run (entry 24, [org] claim form)
- what: the 20:30 run left the half-filled claim form open in the main Mac's Chrome for
  Alejo. The next run, asked to finish it, couldn't see that tab: each session only sees its
  own tab group. It reopened the form from the email's prefilled link and filled it again, so
  Chrome now has two copies of the form, and Alejo must close the old one so he doesn't
  submit the wrong one.
- class: browser work left "ready for Alejo" can't be picked up by a later run.
- fix: when a run leaves a tab for Alejo, record its URL and what was filled in the item
  (`tab:` plus the filled fields), and have any follow-up run reopen from that URL and
  say "close the older tab" in its answer; where the site saves drafts, note that too.

## 2026-12-03 agent-can-start-mac-threads

- status: fixed 2026-12-03 (Alejo approved the fix in the ad-hoc BB thread: the server's BB machine
  `agent-server` re-enrolled as `alejo` (<id>); `agent`'s machine <id> removed,
  its credential now answers 403 "machine not authorized"; `agent` has no `bb`; the deputy runner calls
  `alejo`'s `~/.local/lib/bb-connect/bb`; `server/server/checks/agent-has-no-bb.sh` passes)
- seen: 3 Dec, building the Mac deputy. Since the 1 Dec fix for bb-cli-not-connected-on-server, `agent`
  held the BB Connect machine credential and could run `bb thread create` in the `systems` project, which
  starts a thread on the Mac as Alejo with full permissions, with no confirmation. `mac-run`'s approval
  and the deputy's confirm panel could both be bypassed that way, and `server/docs/setup.md` still said
  "`agent` has no way to become `deputy`".
- class: a capability added to fix one friction widened what the least-trusted user can do, and the
  written security claims weren't rechecked.
- fix: BB credentials only with `alejo`; a check script that fails when `agent` can reach BB.

## 2026-12-03 stale-status-prose

- status: fixed 2026-12-03 (Alejo approved four parts in a BB session: `agent` and `deputy` get a
  `~/.claude/CLAUDE.md` (sources in `server/server/`) with the trust model and the rule that state is
  checked where it lives; `docs/capabilities.md` replaces agent-services.md as the one list of what agents
  can do, each row with its check, and `tests/test_capabilities.py` fails when a brief names a tool or
  route it lacks; `desk-pipeline/live.py` checks every capability and the docket and reply runs get its
  output; `until:` on a friction or item is run before each docket and closes the entry when it passes)
- seen: 2 and 3 Dec. Friction xai-no-route said "waits on Alejo saving item xai" for days after the
  key was saved and `/_status` showed the route live; the services doc said "not set up yet", and the
  2 Dec docket repeated it as his to-do (entry 22). `mac-run`, built 26 Nov, was documented in
  agent-services.md and bb-plugin's AGENTS.md, but the docket and reply briefs never pointed there, so
  the docket kept marking Mac work as Alejo's. `server/docs/setup.md` kept saying "`agent` has no way
  to become `deputy`" after `agent` could start Mac threads (agent-can-start-mac-threads).
- what: two kinds of fact kept going wrong. State (is it set up, working, done) was copied into prose
  and nothing rechecked it. Knowledge (what agents can do and how) was written where the agent that
  decides doesn't read, and `agent` had no instructions common to every job.
- class: status written as prose, and capabilities documented away from the brief that decides.
- fix: state is checked where it lives and handed to each run; a waiting entry carries its own check;
  knowledge lives in one list that every brief links to and a test guards.

## 2026-12-03 whatsapp-receiver-failing-unseen

- status: fixed 2026-12-04 (4 Dec docket entry 32: the session was still linked. WhatsApp refused the login with
  reason 405, an outdated client version, and `wa.js` reconnected silently until the 180 s timeout. `wa.js` now asks
  web.whatsapp.com for the current version and exits with the reason after 3 refusals. With the login fixed, Baileys
  6.7.24 still couldn't decrypt the queued `@lid` messages, so it is now 7.0.1; the first runs archived ~740
  messages from 1 Dec 00:49 to 4 Dec 12:19. Messages WhatsApp delivered while it failed are lost if it never
  redelivers them. Class: the docket now raises a `unit:<name>` fix entry for any failed `agent` timer unit
  (`docket.unit_entries`), skipped while a friction waits on that unit with `until:`)
- seen: 3 Dec, building the live checks: `whatsapp-receive.service` has failed on every run since
  1 Dec 00:18 UTC (257 runs; Baileys connects, logs "Timeout in AwaitingInitialSync" and then
  "Timed Out", and the 180 s limit ends it with exit 124). The archive's newest message is from
  1 Dec 00:17, so `msgs` has missed three days of WhatsApp while agent-services.md said "receiving
  every day since 9 Nov". The docket page's Running line marks failed timers, but nothing raised it.
- what: a receiver that feeds what agents read stopped, and nothing told Alejo or the runs.
- class: a copy of Alejo's data going stale with no entry raised; runs then read "nothing found" as
  "nothing was said".
- fix: find why the receive times out (the linked device may have been dropped, which needs Alejo's
  phone for `whatsapp/link`, or Baileys 6.7.24 no longer syncs and needs an update) and get one clean
  run; this entry then closes by its check. For the class: the docket raises a fix entry for any
  `agent` unit `live.py` reports failed, as it already does for watches.

## 2026-12-03 deputy-runs-agents-binary

- status: open
- seen: 3 Dec, writing the deputy's standing instructions. The deputy runner starts
  `/home/deputy/.local/bin/claude`, which is a link to `/home/agent/.local/bin/claude`, itself a link
  into `/home/agent/.local/share/claude/versions/`. `agent` owns all of that.
- what: `agent` can replace the program a confirmed deputy run executes, and it would run as
  `deputy`, which sends as Alejo and has sudo. Alejo's confirmation on the panel covers the request's
  text, not the binary. `server/docs/setup.md` said "`agent` has no way to become `deputy`".
- class: a more trusted user running code or instructions the less trusted user can write (the same
  holds, more weakly, for the deputy working in `/home/agent/best` and reading its `AGENTS.md`).
- fix: give `deputy` its own Claude Code install (`sudo -iu deputy`, the installer, then `/login`
  if its login doesn't carry over) and point the runner at it; add a check beside
  `server/server/checks/agent-has-no-bb.sh` that fails when anything `deputy` executes or is told to
  follow at start-up (`claude`, the broker clients, `~/.claude/CLAUDE.md`) is writable by `agent`.

## 2026-12-03 chrome-login-url-404

- status: fixed 2026-12-04 (4 Dec docket entry 34: Waitrose's `chrome_login:` is the homepage, with what shows
  signed in in brackets; `sources.py` says to open a URL before writing it there; watch `b7c41e09d2f3`'s task logs
  a 404 or a page showing neither state as `ERROR:`, which the docket raises, and `live.py` reads it as `unknown`)
- seen: 3 Dec 18:30 errands run (watch `b7c41e09d2f3`, Waitrose login check). The source's
  `chrome_login:` URL, `https://www.waitrose.com/ecom/my-account`, returns Waitrose's "404 Not
  Found" page, signed in or not, so it can't show the login state. The run read the homepage
  header instead (it showed "Account overview", "Orders" and "Sign out": signed in).
- what: a `chrome_login:` URL in `desk-pipeline/sources/*.md` was never checked to load, and a
  404 looks like neither signed in nor signed out, so a check that trusts it gives no answer.
- class: URLs written into briefs and sources without a check that they still load.
- fix: change Waitrose's `chrome_login:` to a page that loads and shows the account state,
  either the homepage (the header shows "Sign out" when signed in) or the account page's
  current URL, which a signed-in run can find from the header's "Account overview" link.
  Have the watch treat a 404 or error page as `ERROR:` rather than a login result.

## 2026-12-04 live-ok-without-run

- status: fixed 2026-12-04 (4 Dec docket entry 36: `live.unit_line` says `unknown` for a unit with no run since
  boot and `stale` when its last run ended over 3 hours ago, so `ok` needs a recent successful run; `until: unit
  <name> ok` uses the same line, so it no longer passes on a unit that hasn't run)
- seen: 4 Dec morning docket. The live line read "desk-record's last run succeeded (hasn't run since boot)",
  while the newest synced conversation in comms was from 3 Dec 23:01, so the Slack mirrors may have been ~9 hours
  old as the docket built [name]'s, [name]'s and [name]'s entries.
- what: systemd reports `Result=success` for a unit that hasn't run since boot, and `live.py` turned that into `ok`.
- class: a status reported `ok` without evidence of a recent run.
- fix: `ok` only with a successful run that ended recently; no run is `unknown`, an old one `stale`.

## 2026-12-04 agent-shell-path

- status: fixed 2026-12-17 (docket entry 32: agent's `~/.claude/settings.json` on the server now sets `env.PATH` with `~/.local/bin` first, and a SessionStart hook, `clerk/bin/agent-session-path`, appends `export PATH=~/.local/bin:$PATH` to `$CLAUDE_ENV_FILE`, which the Bash tool sources after the shell snapshot, and warns the run if `gog`/`gh` still resolve elsewhere. Checked with `claude -p` started from `env -i PATH=/usr/bin:/bin`: the Bash tool found `~/.local/bin/gog` and `gh`. settings.json is not in git; earlier: reopened 2026-12-08, the 6 Dec `~/.bashrc` fix didn't reach the Bash tool)
- seen: 4 Dec call run ([name], <id>); 8 Dec call run ([name], <id>:
  `gog: command not found` until the run prefixed PATH); 8 Dec call run ([name], <id>:
  same, `gog: command not found` until the run prefixed PATH); 9 Dec call run (coaches meetup, <id>: same); 10 Dec call run ([name], <id>: same; 14 Dec call run ([name], <id>: same); 17 Dec call run ([name], <id>: same); 17 Dec call run ([name], <id>: same)
- what: the call job's unit sets `PATH=%h/.local/bin:...`, but the Bash tool inside the
  Claude run starts a fresh shell from the user profile, whose PATH lacks `~/.local/bin`,
  so `gog` was "command not found" until the run prefixed PATH itself.
- class: broker wrappers in `~/.local/bin` missing from the agent's own tool shells, as in
  gh-shadowed but one layer down (unit env doesn't reach the Bash tool).
- fix: add `~/.local/bin` to PATH in `agent`'s `~/.profile`/`~/.bashrc` (before system
  dirs), so every shell the Bash tool starts finds the wrappers. Since that isn't enough (8 Dec),
  also set `PATH` in the `env` block of `agent`'s Claude settings, which the Bash tool does use.

## 2026-12-04 review-page-drops-fast-picks

- status: fixed 2026-12-17 (docket entry 35: the review-page skill in dotfiles, b7c3cd2 and df03814, now saves through `review-save.js`, a queue that sends saves in order, retries failures, keeps unconfirmed saves across a reload, marks each unsaved item and shows a pending counter; SKILL.md requires it for every page. serve.py file-locks answers.json. The website monthly review page got the same fix in desk 2d8421fd, live once the Mac's desk checkout pulls. Headless tests: 30 rapid saves with injected failures all saved; 32 fast F presses on the website page saved every pick. Two old one-off pages in ~/work/ops/projects, not running, still have the bug)
- seen: 4 Dec reply run (docket entry 30, website monthly review at localhost:4488 on the main Mac)
- what: pressing F 22 times in quick succession moved through all 22 items, but only 3 picks were
  saved (the counter read 5 of 24). Each press advances to the next item before its save
  finishes, and nothing marks a pick that failed to save. Picking one at a time, waiting for
  the counter to change, saved all 24.
- class: review pages that accept a pick and move on before the save is confirmed, so a fast
  reviewer (Alejo or an agent) loses picks silently.
- fix: in the review-page skill's template, queue saves so none is dropped (or save the whole
  pick set each time), and show an unsaved or failed marker on an item until the server
  confirms it.

## 2026-12-05 whatsapp-undecryptable-messages

- status: fixed 2026-12-05 (relinked 18:50 UTC, the old session kept in
  `~/.local/share/whatsapp-cli.replaced-20261205-184818`. Every message the Mac app had from then to 20:45 UTC, 17,
  was archived and readable, and the receiver's runs logged no decrypt errors. The class part, a daily
  readable-share check on the docket, isn't built)
- seen: 5 Dec, testing the WhatsApp archive against the Mac app's database (every message the app had from
  10 Nov to 4 Dec 13:34, matched by `key.id`): from 10 to 30 Nov the archive had 99% of real messages, and
  the misses were channel posts. From 4 Dec 13:34 to 5 Dec 18:15 (after the 4 Dec fix, Baileys 7.0.1), the app
  had 342 messages: the archive read 309, got 30 it never decrypted (`messageStubType` 2, "Invalid PreKey ID" or
  "No matching sessions"), 21 of them in direct chats, and missed 3. Another ~5,600 failures a day are protocol traffic from
  Alejo's own phone (his own lid, "Bad MAC"), not messages. 1 Dec is lost: 1 of 308 messages archived.
- what: the archive silently drops a share of group messages, so "not in the archive" doesn't mean "not said".
- class: a copy of Alejo's data that degrades partially; nothing measures how much of it is readable.
- fix: find why the receiver's sessions and pre-keys disagree with senders (likely state left from the 1–4 Dec
  failures or the 6.7.24 to 7.0.1 upgrade); relinking with `whatsapp/link` resets them and needs Alejo's phone.
  For the class: the docket raises an entry when the share of undecryptable messages in a day passes a threshold.

## 2026-12-07 chrome-unresponsive-unattended

- status: fixed 2026-12-17 (docket entry 36, clerk 6b3165c: `live.py` has a `chrome` line that asks the main Mac's extension (by deviceId) for its tab groups through `claude --claude-in-chrome-mcp`, no model run, 15 s limit; `render-page URL` renders public JavaScript pages in headless Playwright Chromium with no logins and has its own `live.py` line; both are rows in docs/capabilities.md, and the Chrome row now names the deviceId instead of "Browser 1". Tested on a JavaScript-only public page)
- seen: 7 Dec 07:30 morning generate run: `navigate` failed with "tabs_context_mcp lookup did not respond within 8s" while trying to read a JavaScript-only page (unlisted, so not in the site's public API).
- what: the run had no way to read a JS-rendered page and fell back to a sender's description of the page.
- class: unattended runs can't tell ahead of time whether Chrome is reachable, and have no headless fallback for JS-rendered public pages.
- fix: have `live.py` report whether the Chrome extension answers, so runs check before relying on it; add a headless browser (e.g. Playwright on the server) for public pages that need JavaScript.

## 2026-12-09 some-org-gog-token-expired

- status: open
- seen: 9 Dec call run (coaches meetup, <id>): `gog -a you@work.example gmail search`
  answered "OAuth token expired or revoked (invalid_grant); run 'gog auth add <email>' to re-authorize".
  10 Dec call run ([name], <id>): same error, still expired.
  14 Dec call run ([name], <id>): same error, still expired.
  16 Dec call run ([name], <id>): same error, still expired.
  18 Dec call run ([name], <id>): same error, still expired.
  18 Dec call run ([name], <id>): same error, still expired.
- what: Step 4's email lookup on the [org] account was skipped; anything filed or searched on that
  account fails until it's re-authorised, and nothing told the run beforehand.
- class: a broker credential that expires silently; runs discover it mid-task.
- fix: Alejo re-authorises `gog auth add you@work.example` (needs his sign-in). For the class:
  have `live.py` make one cheap call per gog account so the docket raises an expired token the day it happens.

## 2026-12-12 broker-github-route-503

- status: fixed 2026-12-17 (docket entry 33, clerk 6a7f65f: desk sync treats a broker 503 like a connection error, reads `/_status` for the route, waits with backoff, raises one alert naming the route and reason and starts no repair; repair runs may run `curl -s http://127.0.0.1:8790/_status` and their brief says to. Tests in tests/test_repair.py. A 502 from the broker still starts a repair)
- seen: 12 Dec 04:30 record couldn't pull or push `/home/agent/best/systems/desk`. NOT repaired, its jobs stay blocked: I found nothing in the clone to repair, and I changed nothing. `git status` shows main at b368bd7f, level with origin/main. There are no changed or untracked files and no rebase or merge in progress. I ran `git pull --rebase` and `git push`, and both failed with the same error as the record job: the broker at http://127.0.0.1:8790/github/ answered 503. I tried to ask the broker's /_status which route is down, but curl isn't allowed in this run. I didn't open the copy of uncommitted files because the clone had nothing uncommitted. Needs Alejo: Look at the broker's /_status (as alejo: `curl -s http://127.0.0.1:8790/_status`, or `svc status agent-broker`) to see why the `github` route is down. If the GitHub token item in `server-agents` is missing, expired or unreadable, renew it there. The broker picks it up within 5 minutes. After that, the record job should sync without any change to the clone. If the route already shows live by the time you look, it was a short outage, and the next run will sync by itself. (what was there before the repair: `/home/agent/.local/share/desk-pipeline/repairs/20261212T043020062490Z-desk`)
- what: This is a guess, because I couldn't read /_status. The broker is running, since it answers 503 rather than refusing the connection. But its `github` route is unusable. Since the agent-credentials fix, the broker answers 503 for a route whose 1Password item it can't read or use. So the GitHub token item in `server-agents` is probably unreadable, renamed or expired, or 1Password couldn't be reached when the broker last re-listed the vault (it does that every 5 minutes). It's also possible GitHub itself refused the token. The clone and the record job are not at fault.
- class: A credential or route outage on the git remote looks like a broken clone. The 21 Nov fix (broker-down-blocks-desk-sync) only catches 'connection refused', so a 503 from a running broker still starts a repair, and a repair can only fix git state.
- fix: In the desk sync code, treat an HTTP 503 from 127.0.0.1:8790 the same way as a connection error. Check /_status for the `github` route and wait with backoff. If the route is still down, raise one alert naming the route and the reason /_status gives, and don't start a repair. Also allow repair runs to read the broker's /_status (`curl -s http://127.0.0.1:8790/_status`), so they can name the cause instead of guessing.

## 2026-12-15 gog-missing-from-call-run-path

- status: merged into agent-shell-path 2026-12-17 (fixed there)
- seen: 15 Dec Granola call run (<id>, [name]): `gog` gave "command not found";
  the run's Bash shell had PATH `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:...`
  without `~/.local/bin`, although every desk unit sets it. Claude Code's Bash tool
  rebuilds the shell from the user's profile, which seems to drop the unit's PATH.
  Worked around with `export PATH=$HOME/.local/bin:$PATH` in each command.
  16 Dec call run ([name], <id>): same; called `~/.local/bin/gog` by full path.
- class: broker wrappers in `~/.local/bin` (`gog`, `gh`) not on PATH inside agent runs
  (see 2026-11-01 gh-shadowed).
- fix: add `~/.local/bin` to PATH in `agent`'s `~/.profile`/`~/.bashrc`, so shells the
  Bash tool starts find the wrappers whatever the unit sets.

## 2026-12-15 call-job-path

- status: merged 2026-12-17: the PATH part into agent-shell-path (fixed there, with the startup check), the [org] token part into some-org-gog-token-expired
- seen: 15 Dec Granola call run ([name], <id>)
- what: the call job's shell had no `~/.local/bin` on PATH, so `gog` was "command not found"
  and `gh` fell through to the unauthenticated `/usr/bin/gh`; the run worked around it with
  `export PATH=$HOME/.local/bin:$PATH`. The same run found `gog -a you@work.example`
  failing with `invalid_grant` (token expired or revoked), so the [org] Gmail and
  calendar checks the call skill asks for couldn't run.
- class: the 2026-11-01 gh-shadowed PATH fix didn't reach every unit or launcher that starts
  agent runs (here, the call job), and a broker account can lapse without a run noticing.
- fix: set PATH in the launcher that starts call jobs (desk-pipeline/calls.py or its unit)
  the same way as the desk and mail units, and add a startup check to the job that fails
  loudly when `command -v gog` isn't `~/.local/bin/gog`. Re-authorise the [org] account
  in the broker (`gog auth add you@work.example`, Alejo's sign-in), and have `live.py`
  report each gog account's token.

## 2026-12-16 website-codex-request

- status: open
- seen: 16 Dec errands run (watch 3cefaf8e)
- what: on 15 Dec Alejo asked to move the weekly website publisher to his Codex credentials
  and the latest Codex model. The request was added to the read-only watch's task.md, but
  nothing changed it: the weekly `run` still calls `claude-fable-5-2` through claude-rotate,
  and website-weekly.service still says Claude Fable 5.2. The watch's log of 15 Dec says
  "Codex server preflight passed", which reads as if the move was done.
- class: a change request recorded on a read-only watch, which no run is allowed to carry out,
  so it stays silent.
- fix: reply runs should turn change requests into an errand or desk item, not watch text. Here:
  switch `weekly/run` and the service to the Codex CLI with Alejo's Codex login before the
  2026-12-21 17:30 run.

## 2026-12-17 chrome-browser-names-swapped

- status: open
- seen: 17 Dec errands run (watch b7c41e09d2f3)
- what: `list_connected_browsers` now lists the main Mac (deviceId `<id>`) as
  "Browser 2" and the other Mac as "Browser 1". `docs/capabilities.md`, the watch brief and
  the friction of 21 Nov call the main Mac "Browser 1". This run went by deviceId, so the
  check worked, but a run going by the name would pick the Mac without the logins.
- class: a brief identifying something by a label the extension assigns and can reorder.
- fix: drop the "Browser 1" label from the Chrome row and the watch task.md and name only the
  deviceId (or Alejo renames the extensions on each Mac to "main Mac" / "other Mac").

## 2026-12-17 claude-login-expiry-unseen

- status: open
- seen: 17 Dec docket reply run (testing entry 32's PATH fix with `claude -p`): Claude Code warned
  "this sign-in ends between 2026-12-18 and 2026-12-21 ... Run claude auth login before then, or use
  claude setup-token for unattended jobs". `claude auth status` for agent's default profile shows
  `loginExpiresAt: 2026-12-21T08:35Z`. Not checked: which of claude-rotate's profiles the
  pipeline's runs would pick once it lapses.
- what: the login every unattended Claude run depends on can lapse in days, and only an
  interactive warning says so; `live.py` has no line for it.
- class: a credential that expires silently, as in some-org-gog-token-expired, here for
  the Claude login itself.
- fix: have `live.py` report each claude-rotate profile's `loginExpiresAt` and raise a
  docket entry a week before; move unattended jobs to a `claude setup-token` long-lived
  token (Alejo's sign-in). Until then Alejo runs `claude auth login` as agent before 21 Dec.

## 2026-12-18 gog-relative-file-paths

- status: open
- seen: 18 Dec Granola call run ([name], <id>)
- what: `gog docs create --file placeholder.md`, run from inside the call's scratch folder,
  failed with `stat /srv/agent-broker/empty/placeholder.md: no such file`. The broker runs
  gog in its own empty folder, so a relative path resolves there, not in the caller's
  folder. An absolute path worked.
- class: commands proxied through the broker run with the broker's working directory, not
  the caller's (same root cause as `gh repo clone` failing in agent-credentials).
- fix: have the `gog` wrapper on agent's PATH turn relative `--file`/`--out` arguments into
  absolute paths (or pass the caller's cwd to the broker and `chdir` there), and fail with a
  message naming the caller's folder when the file is outside `/srv/agent-share`.
