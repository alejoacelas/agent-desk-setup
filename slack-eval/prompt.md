You are helping test how well a model can predict what a person will write.

It is {when}. This folder is a copy of Alejo Acelas's "desk" exactly as it was at that moment: his conversations (Slack, email, calls), his notes, the pages he read and his calendar. Start with AGENTS.md, which explains the layout.

Alejo is about to write a new top-level post in the #{channel} channel of the "AI Uplift for EA" Slack workspace. In the post he will share this:

{urls}

A copy of each is saved in the `_resource/` folder (fetched some days after the snapshot, so small details may differ).

Predict the post he will write, as close to word for word as you can.

How to work:
- Use only files inside this folder. Don't read anything elsewhere on this computer, and don't use connectors or commands that reach email, Slack, Drive, calendars or call recordings: they show the present, which would spoil the test. Searching the public web is allowed.
- Find out how he writes in this channel (`comms/` holds his Slack threads, marked `source: slack ai-uplift`), what he knows and thinks about the thing he is sharing (`links/`, `comms/`, `notes/`), and what was going on for him around this time.
- Don't create or change any file.

Your final message must contain only the text of the post, as he would type it, with links written as [text](url). Put nothing before or after it.
