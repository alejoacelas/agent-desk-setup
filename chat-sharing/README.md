# Let contributors choose which chats to share

Reading hundreds of chats one by one is expensive. A single “share everything” button asks people to remember every sensitive detail they ever typed. This prototype lets someone decide at three levels — a broad category, a smaller group, or an individual chat. The last step is a preview and a local download. The contributor decides whether to send the file.

## What the defaults decide

[The menu](app/menu.json) keeps personal conversations private by default and asks about conversations involving other people. Routine work and unpublished drafts start selected. That last choice makes review quicker for the original coaching exercise, but could be a poor default for unpublished research. Change the menu before collecting anything.

[The builder](scripts/build.py) removes tool output and replaces patterns such as email addresses, amounts and Google Docs links. Names, contextual clues, file names and unusual identifiers can survive. The preview matters. Don't promise anonymity.

## How the pieces fit

1. [Describe](prompts/describe-chats.md) each conversation, including why someone might hesitate to share it. Save one JSON object per line in `data/descriptors.jsonl`.
2. [Group](prompts/organize-chats.md) those descriptions. Save the facets array in `data/facets.json`, the groups as an object mapping IDs to labels in `data/task_groups.json`, and the assignments as `data/assign.jsonl`. Match the facet and group IDs to the menu, including its priority list. The builder expects `conversations/part-*/conversations.json` under the export folder.
3. From this directory, run `python3 -I scripts/build.py <export-folder>` against a Claude chat export. Open [the review screen](app/index.html) locally after building. It needs the generated `app/data.js`.

The public screen omits the original coaching agreement. Agree on recipients and retention before collecting data. Review and download run locally. If a hosted model does the classification, that provider sees the input before the contributor makes any choices. Decide whether that processing is acceptable first. No transcripts or generated data are included here.
