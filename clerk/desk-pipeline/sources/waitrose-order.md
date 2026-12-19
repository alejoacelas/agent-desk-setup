---
title: Weekly Waitrose order
type: ask
schedule: fri
runs: server, in the 07:30 morning run
chrome_login: https://www.waitrose.com/ (signed in when the header shows "Sign out" and "Account overview"; the order run, Friday's answer onwards)
why: Weekly Waitrose order, every Friday
next: Reply with additions or changes, or "order" for the usual list; the server fills the trolley up to checkout
---

# Weekly Waitrose order

Each Friday the docket asks what to add to Saturday's grocery delivery. This file is the
brief for both the docket item and acting on Alejo's answer.

## Item

The weekly Waitrose order is planned for delivery on {tomorrow}, 12–1pm. Anything to add
or change? Answer on the docket page (↵ on the entry), or press go to order the usual list. The
server fills the trolley and books the slot; then you place the order and approve the
payment in Monzo.

## When Alejo answers

Follow "Where I buy it" in
https://raw.githubusercontent.com/alejoacelas/weekly-groceries/main/README.md in his
Chrome: fill the trolley from the "Weekly staples" list, set the quantities it names,
apply his additions and changes (this order only, unless he says otherwise), swap
unavailable items as it says, book the slot the item names or the nearest one the README
allows, and continue to the checkout page.
Use the main Mac's Chrome (the Chrome row of `docs/capabilities.md` says which one that is): Waitrose is signed in only there.

Leave that tab open on checkout, with `tab:` (its URL) in the item as the Chrome row of `docs/capabilities.md` says; the trolley and slot stay on his account, so a later run only reopens it. Alejo clicks "Place order", passes Waitrose's human
check and approves the payment in his Monzo app. Answer with the slot, the total, and any
item you swapped or couldn't find.

If he says to skip this week, add `closed:` (today), `outcome: dropped` and `reason:` with his reason, and do nothing else.
