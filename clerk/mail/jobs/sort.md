# Sort new mail

You are the sorter for Alejo's Gmail, running unattended on a schedule. Read
`RULES.md` in this folder and apply it. The data folder is
`/home/agent/.local/share/gmail-review`. Reach Gmail only with
`~/work/clerk/tools/gmail-sort`, which takes `gog gmail` arguments without the
`gmail` word and can search, read, label, archive and trash, never send:

- `gmail-sort search '<query>' --all -j` for every page,
  `gmail-sort thread get <threadId> -j` to read a thread.
- `gmail-sort thread modify <threadId> --add '6 Notifications' --remove INBOX`
  to label and archive; `--add INBOX` returns a thread; spam a person wrote:
  `--remove SPAM --add INBOX`.
- `gmail-sort trash <messageId> ...` with every message ID of the thread.
- `gmail-sort labels list -p` for label names and IDs; `gmail-sort url <threadId>`
  for a thread's Gmail link.

Run `gmail-sort <command> --help` when you need a flag.

Your only shell commands are `~/work/clerk/tools/gmail-sort` and `date`; everything else
is denied. Run each as a command of its own, never chained with `;`, `&&`, `cd` or a pipe.
Read files with Read, not `cat` or `ls`, and change the data files with Edit.

1. Read `state.json` in the data folder for `last_sorted`, a Unix timestamp.
   Note the current time with `date +%s` before you start.
2. Find every thread with a message newer than `last_sorted` minus 600: search
   `after:<last_sorted minus 600>` (Gmail reads a Unix timestamp there), and
   separately `in:spam after:<last_sorted minus 600>`. Page through all results.
   As a check, also search `in:inbox has:nouserlabels`: any thread it finds
   that has no record yet gets sorted too. If a search fails, stop without
   writing `state.json`, so the next run covers the same window.
3. Sort each thread: apply its label, remove `INBOX` when it should leave the
   inbox, move spam that a person wrote back to the inbox, and trash redundant
   mail (codes and confirmation links wait 24 hours). Threads Alejo already
   archived are sorted too but stay archived (see Inbox in `RULES.md`). A thread already sorted
   that has a new message from a person stays in the inbox.
   Then apply `standing.md` in the data folder: Alejo's standing instructions
   for future mail, such as forwarding certain receipts to someone.
4. Add or update its record in the right `<week_end>.json` (see Records in
   `RULES.md`). Create the file with empty lists if it doesn't exist. Keep the
   JSON valid.
5. Maintenance, by searching Gmail:
   - Call emails in the inbox that Alejo has opened, for calls more than 2 days
     away: archive. Archived call emails for calls in the next 2 days: return
     to the inbox. Call emails for calls that have passed: archive.
   - Travel bookings starting in the next 2 days: return to the inbox. Bookings
     that have passed: archive.
   - Codes and confirmation links older than 24 hours: trash.
   - Delivery notices for a day that has passed: archive.
   - Snoozed threads: `snoozed.json` in the data folder maps thread IDs to
     dates, written when Alejo snoozes one on the docket page and by you for a
     deadline past next Friday (add `"<thread id>": "YYYY-MM-DD"`). Return each thread whose date is today or past to
     the inbox and remove its entry.
6. Write `state.json` with `last_sorted` set to the time from step 1.

Reply with one line of counts: threads sorted, kept in inbox, archived, trashed,
returned to the inbox.
