# Choosing which chats to share

A prototype for someone handing their Claude chat history to a colleague who studies how people use AI at work. A model describes and groups the chats, a script cleans them, and a local page lets the person switch categories, groups or single chats between "Share" and "Keep private", then downloads a file of the chosen ones. I built it for a coaching exercise.


## Decisions

1. **The person decides at three levels: five categories, the groups inside each, and single chats.** A choice lower down overrides the one above it. Hundreds of chats can be settled in a few clicks, and any one of them can still be opened and changed. The cost: whoever approves a group without opening it is trusting the model's sorting.
2. **Each category starts with a default, set in the menu.** Personal life starts as kept private. Chats about other people and confidential work material start undecided, and the file can't be created while any chat is undecided. Unpublished writing and everyday work start as shared. The cost: sharing drafts by default suited the coaching exercise and would be a poor default for unpublished research.
3. **"Keep private" wins when a chat fits several groups.** A chat is listed in one group, picked by the menu's priority order, and remembers its other sensitive groups. If any of them is kept private, the chat is kept. The cost: sharing a group does not release those chats, and each one has to be switched by hand.
4. **Chats are described by what might make the person hesitate.** The prompts tell the model to ignore what the researcher would find interesting. Inside a group, the chats most likely to be held back come first, so reading the top few is a fair check on the rest. The cost: a model reads every chat before the person has chosen anything, and if that model is hosted, so does its provider.
5. **The script cleans every chat, and the preview shows the result.** Tool calls, tool results and attachments are removed and listed as removed. Messages are cut at 6,000 characters. Email addresses, Google Docs links, money amounts and long runs of digits are replaced and highlighted. The cost: names, file names and details that identify someone by context all remain, and the digit rule also replaces dates.
6. **The page sends nothing.** It reads one local data file, keeps the choices in the browser's storage and ends in a download. Sending the file is a separate act by the person.

## Limits

- It does not make chats anonymous. The page says so, and the preview is the only check.
- A group whose ID is missing from the menu never appears on the page, and its chats are counted and exported as shared. Check the IDs against [the menu](app/menu.json) after grouping.
- Search covers titles and summaries only. The summaries describe people by role, so searching for a name finds it only in a title.
- Chats without a description are dropped without notice. Chats with a description and no group are treated as empty and left out.
- The grouping prompt was written for an earlier screen with one switch per sensitive kind. Its output has to be reshaped by hand into the files the script reads.
- No chats, descriptions or built data are included, and the coaching agreement is left out. Who receives the file and when they delete it is agreed outside the tool.
- Nothing here records how the sorting performed on real chats.

## What is here

Read in the order the steps run:

1. [prompts/describe-chats.md](prompts/describe-chats.md): one JSON line per chat, saved as `data/descriptors.jsonl`.
2. [prompts/organize-chats.md](prompts/organize-chats.md): sensitive kinds, task groups and each chat's assignment. Save them as `data/facets.json`, `data/task_groups.json` (an object mapping ID to label) and `data/assign.jsonl`.
3. [app/menu.json](app/menu.json): the five categories, their defaults, the groups in each and the priority order.
4. [scripts/build.py](scripts/build.py): cleans the chats and writes `app/data.js`. Run `python3 -I scripts/build.py <export-folder>` from this folder. It reads `conversations/part-*/conversations.json` under the export folder.
5. [app/index.html](app/index.html): the review page. Open it locally after building.
