# Calls recorded to share

Some calls are made so that people who weren't on them can read the write-up: Alejo
publishes the notes to a group. The guest reviews such a doc before anyone else sees it,
so it is prepared for that review. The guest gets it straight away, like any call doc,
with a comment saying Alejo hasn't looked at it yet.

## Telling which calls these are

A call counts when either holds:

- In the call, Alejo or the guest says the notes or write-up will be published, posted in
  a channel or sent to a group, or that the guest will get it to review before it goes out.
- In earlier messages with the guest (their items in `comms/`, the invitation, recent mail
  and Slack), the call was set up as one whose notes get shared with others.

Sending the doc to the people on the call, as every call does, doesn't count. Neither does
a passing "feel free to share this". When the evidence is unclear, the call doesn't count.

## Preparing the doc

Fill the doc as Step 9 says, with the full summary and transcript. Before sharing it,
propose the edits below as suggestions, so the guest sees each cut against
the original and accepts or rejects it alone:

```bash
gog -a <account> docs edit <id> "<exact text>" "<replacement>" --suggest --match-case --tab <Summary|Transcript>
gog -a <account> docs suggestions list <id> --tab <tab>     # check what is pending
```

On a Mac the command is `gog-suggest` until the released `gog` has `--suggest`. The text to
find must occur once in the tab and sit inside one paragraph, so a section goes one
paragraph at a time, heading included. Copy the text from `gog docs cat <id> --tab <tab>`:
the doc has curly quotes where the markdown had straight ones.

1. Cut what only the people on the call need: greetings and waiting, someone joining or
   leaving, scheduling, the wrap-up, next steps and action items, the open-questions and
   underlying-dynamics sections, and links to docs the readers can't open.
2. Cut Alejo's own tangents that the guest didn't take up.
3. In the transcript, replace each cut passage with `[…]`. Leave the guest's wording as it is.
4. Add under the date, in both tabs: `Edited and trimmed. […] marks where parts of the call were cut.`
5. When the guest asked the readers for something, add a `<First name> is looking for:` line
   to the summary's opening.
6. Keep the two tabs in step: what is cut from one is cut from the other.

Then flag what the guest may want out but is theirs to decide: internal figures, what their
leadership wants or resists, staffing and hiring, remarks about named people or other
organisations, and blunt labels. Leave the text in place and add one comment per item,
quoting the line, since a comment added this way isn't attached to the text:

```bash
gog -a <account> docs comments add <id> "Claude here, flagged for <First name>'s review. \"<the line>\": <what it is>. Keep or cut? (Also in the summary, Part N.)"
```

Rename the doc `[SHARED] <Topic In Title Case> | <Guest>-Alejo`.

Give each tab a page header, in blue and underlined, that tells readers to ask before passing the doc on:

```bash
gog -a <account> docs header create <id> --tab <tab> --text "Originally shared on Slack. Please ask Alejo before sharing further (you@gmail.com)"
gog -a <account> docs header list <id>                                   # the new header's segment ID
gog -a <account> docs format <id> --tab <tab> --segment <segment ID> --text-color "#0B5394" --underline
```

Readers ask Alejo unless he says they should ask the guest; then the line is
`Originally shared on Slack. Please ask <First name> before sharing further`, without the guest's email.

## Sharing it and telling Alejo

Add this comment last, so it is the newest one the guest sees:

```bash
gog -a <account> docs comments add <id> "Claude here: Alejo hasn't reviewed this doc for sharing yet. Feel free to wait until he messages you before going through it."
```

Then share the doc with the guests as Step 4 says, as writers with `--notify`. Share it
with nobody when Alejo asked to keep the doc private.

Tell Alejo on Slack that the doc went to the guest before his review: the doc link, what
showed the call is to share, how many suggestions and flags it carries, and each guest's
email, so he can review it and then message them. On the agent server the job sends this
from what the run returns.

## After the guest's review

When the guest has gone through one tab, make the other match: suggest in the transcript
every cut they made in the summary, and the reverse, plus anything of the same kind they
would also want out. Rework the summary only if their cuts left it uneven.
