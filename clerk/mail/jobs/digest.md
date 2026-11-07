# Update the digest

It is 07:00 in London and the sorter has just run. Read `RULES.md` in this
folder, especially "Digest". The data folder is
`/home/agent/.local/share/gmail-review`. Use the Gmail connector (load its tools
with ToolSearch) when you need to look at a thread.

1. Note the current time with `date -u +%FT%TZ`. Read `digest.json` (its
   `updated` is the last update) and `done.json`. Drop the topics listed in
   `done.json`, and the entries in `threads` no remaining topic links.
   If `digest.json` doesn't exist, start from the newest `digest-<week>.json`:
   keep its paragraphs and threads, give each paragraph the id
   `<week>-<its id>`, and treat `<week>` at 12:00 London as the last update.
2. Collect new mail: records in the `????-??-??.json` files whose `date` is
   after the last update, from the `summary`, `calls` and `deleted` lists.
3. Collect topics to revisit: runs in `runs/*.json` whose `paragraph_id` is a
   remaining topic and that started or finished after the last update, and
   errands in `errands/<run id>/` whose `log.md` changed since then.
4. Rewrite the digest following "Digest": merge new mail into open topics,
   start topics for new things, and rewrite every topic from step 3 so it says
   where things stand. Rewrite rather than append. Keep ids; set a topic's
   `updated` to the current time only if its text changed.
5. On Fridays, if no open topic's id starts with `groceries-`, add one under
   `3 Orders` with the id `groceries-<YYYYMMDD>` (today's London date) and the
   text: "The weekly grocery order is planned for delivery on
   <day and slot>. Anything to add or change? Press Space and tell
   me, or say \"order\" to go ahead with the usual list. I'll fill the trolley
   and book the slot; then you place the order and approve the payment in
   your bank app." Merge grocery order and delivery emails into the open `groceries-`
   topic.
6. Set the top-level `updated` to the current time and write `digest.json`.
   Check that it parses with `python3 -m json.tool /home/agent/.local/share/gmail-review/digest.json` and that every
   link target is in `threads`.

Reply with one line: topics now open, topics changed, new emails covered.
