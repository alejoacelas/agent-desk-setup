# Canon: asking a library and checking the answer

A page for asking a question across a collection of works and checking each answer against the text it came from. The real library is private and is not in this repository. This folder holds one self-contained demo of its Ask screen: [try it](https://alejoacelas.github.io/agent-desk-setup/canon/).


## Decisions

1. **Every passage carries its paragraph number, and the paragraphs before and after it are one click away.** The reader can test an interpretation against the surrounding text without opening the whole work. In the demo's "Two rounds of estimates" note, the next paragraph says the comparison could not isolate the effect the quote seems to show. The cost: the reader gets one paragraph on each side, and has to open it to be corrected.
2. **Matching passages are listed before any interpretation.** "Quick picks" gives titles and paragraph numbers. "Deep reading" follows, with one line per passage on why it matters and, when two matches share a shelf, a paragraph comparing them. The cost: interpretation covers only what the search found, so a work the search misses is never read.
3. **Works sit on shelves, and a question can be limited to one shelf.** The cost: a matching passage on another shelf is not shown.
4. **The demo is one file that makes no network request.** Its content policy blocks every outside load, so the notes, the search and the interpretations are all written into the page. It opens anywhere and exposes nothing from the private collection. The cost: nothing in it is the real search or a real model.

## Limits

- The demo holds four invented field notes on two shelves. It shows how reading and checking work, and says nothing about search quality.
- Search is keyword matching on words of four letters or more. Notes are ranked by how many of the question's words they contain.
- The interpretations are prewritten. The comparison paragraph exists for two cases only.
- Each passage can be rated 1 to 3. Ratings are kept in memory, nothing uses them, and they reset on reload.
- How the real library chooses its works, builds its index and writes its interpretations is not documented here.

## What is here

- [index.html](index.html): the whole demo. The four notes are the `works` list at the top of the script, and `show()` does the matching and builds the page.
