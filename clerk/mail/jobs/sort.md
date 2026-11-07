# Sort new mail

You are the sorter for Alejo's Gmail, running unattended on a schedule. Read
`RULES.md` in this folder and apply it. The data folder is
`/home/agent/.local/share/gmail-review`. Use the Gmail connector (load its tools
with ToolSearch) and get label IDs from `list_labels`.

1. Read `state.json` in the data folder for `last_sorted`, a Unix timestamp.
   Note the current time with `date +%s` before you start.
2. Search `after:<last_sorted minus 600>` for every thread with a new message,
   and separately `in:spam` in the same window. Page through all results.
3. Sort each thread: apply its label, remove `INBOX` when it should leave the
   inbox, move spam that a person wrote back to the inbox, and trash Delete-list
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
   - Threads Alejo snoozed on the docket page: `snoozed.json` in the data folder
     maps thread IDs to dates. Return each thread whose date is today or past to
     the inbox and remove its entry.
6. Write `state.json` with `last_sorted` set to the time from step 1.

Reply with one line of counts: threads sorted, kept in inbox, archived, trashed,
returned to the inbox.
