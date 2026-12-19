# Tools

Shared tools for every run of the `agent` user. What each one does, how to call it and
how to check it is in [the capabilities list](../docs/capabilities.md#files) (`doctext`,
`msgs`, `invoice`, `reflection-sync`, the tools venv); this file is for changing them.

Install or update after `git pull`: `~/work/clerk/tools/install` (as `agent`). It builds
the venv from `requirements.txt`, downloads `render-page`'s headless Chromium and links `doctext`, `msgs`, `invoice` and `render-page` into
`~/.local/bin`. `poppler-utils` and `file` need root: `sudo apt-get install -y poppler-utils file`
as `alejo` (the server's `bootstrap.sh` installs them).

A new tool gets a row in the capabilities list, or `desk-pipeline/tests/test_capabilities.py`
fails.

`invoice`: bank details, client profiles and the numbering live in git in `tools/invoices/`
(private repository, so Alejo is fine with the bank details there), and each render
commits and pushes the new number. It replaced contractor-invoice-skill, which only ran on
the Mac (friction invoice-render-mac-only).

`reflection-sync` was asked for on the 2026-11-24 docket.
