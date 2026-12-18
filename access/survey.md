# How other tools handle access

Research notes from December 2026. These are leads to follow, not verified product guarantees. Check the linked sources before relying on a particular control.

## Questions to ask

### Google Drive/Docs sharing roles and link levels

A named role is a bundle that silently includes or excludes secondary capabilities (history, resharing, copying). Our reduced forms should be named by what the requester can learn, and the secondary leaks (history, metadata, resharing) spelled out.

[Drive help: share files, roles, download/reshare checkboxes](https://support.google.com/drive/answer/2494822) · [Docs help: viewers cannot see version history](https://support.google.com/docs/answer/190843?co=GENIE.Platform%3DDesktop&hl=en) · [Drive help: stop, limit or change sharing (copies persist, prevent download)](https://support.google.com/drive/answer/2494893?co=GENIE.Platform%3DDesktop&hl=en)

### Google Drive 'Request access' flow

Google offers two places to answer: the inbox (where the request arrives) and the document itself (where the owner already has the subject in mind). Silent decline is built in as a social escape valve, at the cost of leaving requesters unsure.

[Docs help: what happens after you request access](https://support.google.com/docs/answer/6211862?hl=en-GB) · [Workspace Updates 2020: grant access directly from Gmail](https://workspaceupdates.googleblog.com/2020/10/dynamic-emails-google-drive-access-requests-gmail.html) · [Workspace Updates 2023: respond to requests inside the file](https://workspaceupdates.googleblog.com/2023/06/respond-to-access-requests-for-google-workspace-files-efficiently.html)

### Google Docs @-mention and Drive Access checker

The cheapest moment to ask an owner is when they themselves are pointing someone at the material. The default should be the narrowest grant that makes the reference work.

[Workspace Updates 2020: mention a user; prompt if they lack access](https://workspaceupdates.googleblog.com/2020/10/mention-a-user-directly-in-google-docs.html) · [Workspace Updates 2018: Access checker defaults to recipients only](https://workspaceupdates.googleblog.com/2018/04/smarter-sharing-of-files-with-updated.html)

### Google Drive expiring access

Expiry should be offered at grant time, not as a later clean-up task, because owners will not come back to revoke.

[Workspace Updates 2022: expiring access when sharing](https://workspaceupdates.googleblog.com/2022/10/expiring-access-controls-google-drive.html) · [Drive help: set an expiration date](https://support.google.com/drive/answer/2494893?co=GENIE.Platform%3DDesktop&hl=en)

### Gmail confidential mode

Revocable, view-only disclosure is useful but leaky, and Google says so on the help page. Our design should say plainly that anything shown to a person (or an agent's context) can be copied.

[Gmail help: send and open confidential emails](https://support.google.com/mail/answer/7674059?co=GENIE.Platform%3DDesktop&hl=en)

### Slack public vs private channels and search

Hiding existence removes the request path entirely: if nobody can discover a private channel, nobody can ask for it. Our design wants the opposite trade, discoverability of existence with gated content.

[Slack help: public vs private channels and search](https://slack.com/help/articles/360017938993-what-is-a-channel) · [Slack help: join a channel (private only by being added)](https://slack.com/help/articles/205239967-Join-a-channel)

### Slack Connect channel approvals

Approval can be set per counterparty ('always fine with this partner'), which turns many individual decisions into one standing rule.

[Slack help: manage Slack Connect approval settings and requests](https://slack.com/help/articles/115005912706-Manage-Slack-Connect-channel-approval-settings-and-invitation-requests)

### Slack enterprise search (federated, permission-aware)

Querying the owner's store at request time, with the requester's identity, avoids stale permission copies. It also means the requester learns nothing about what they cannot see, which removes discovery.

[Slack Engineering: how enterprise search was built to be secure and private](https://slack.engineering/how-we-built-enterprise-search-to-be-secure-and-private/)

### Notion sharing and permissions

Notion separates 'findable' from 'openable' ('Hide in search') and lets access follow a field like assignee, so grants follow the work rather than being set by hand.

[Notion help: sharing and permissions](https://www.notion.com/help/sharing-and-permissions)

### Confluence Cloud page restrictions and access requests

Confluence asks the owner while they are looking at the page, and routes past absent owners automatically. The fallback chain (owner, creator, last editor, admin) is a ready model for who answers when the owner is busy.

[Atlassian: change who can find content; requests and routing order](https://support.atlassian.com/confluence-cloud/docs/add-or-remove-page-restrictions/) · [Atlassian: manage (or turn off) Confluence access requests](https://support.atlassian.com/confluence-cloud/docs/manage-confluence-access-requests/)

### Figma 'Ask to edit'

Letting any current editor approve, not just the owner, spreads the load. The in-file badge again puts the decision where the subject is already open.

[Figma help: request to edit a file](https://help.figma.com/hc/en-us/articles/4408435431319-Request-to-edit-a-file)

### SharePoint access requests

A member's attempt to share onward can be turned into a request to the owner, which is a model for 'a coworker's agent wants to pass your material to a third person'.

[Microsoft Support: set up and manage access requests](https://support.microsoft.com/en-us/sharepoint/sharepoint-sharing-and-permissions/set-up-and-manage-access-requests)

### Box collaborator roles

Box's Uploader shows that a 'can't read' role can still leak what exists through file names and metadata. Our reduced forms need to state whether titles and metadata are included.

[Box docs: collaborator permission levels table](https://docs.box.com/en/box-fundamentals/for-users/collaborating/collaborating-by-inviting-others/understanding-collaborator-permission-levels)

### Google Calendar sharing levels and free/busy

Free/busy works because it is a fixed, pre-agreed projection that needs no per-request review. Pre-defining such projections over each person's store removes most review.

[Google Calendar help: share your calendar, permission table](https://support.google.com/calendar/answer/37082?co=GENIE.Platform%3DDesktop&hl=en)

### Outlook calendar permissions

Outlook has an intermediate level (title and location, no body or attendees), showing a ladder of disclosure rather than a binary. Our reduced forms can be such a ladder.

[Microsoft Support: share your calendar in Outlook on the web](https://support.microsoft.com/en-us/outlook/share-your-calendar-in-outlook-on-the-web)

### Google Calendar appointment schedules

Combining several private sources into one derived answer is safe when the answer is narrow (open/closed). This is the 'unavailable Tuesday 10:00' form, already shipped.

[Workspace Updates 2023: booking page checks multiple calendars](https://workspaceupdates.googleblog.com/2023/01/check-availability-multiple-calendars-appointment-schedules-google-calendar.html) · [Calendar help: create an appointment schedule](https://support.google.com/calendar/answer/10729749?hl=en)

### Apple Find My / Messages location sharing

Offering 'for an hour / until end of day' as first-class buttons makes temporary disclosure the easy choice. Our grants should default to short, named durations.

[Apple Support: share your location with iPhone (durations)](https://support.apple.com/en-us/105104) · [Find My on iPhone user guide](https://support.apple.com/guide/iphone/share-your-location-iph01954dc44/ios)

### iOS permission prompts and Apple HIG guidance

Tie the grant to an action the owner is already taking (the location button) rather than a separate dialog. Ask when the feature is in use, not up front.

[Apple HIG: Privacy (requesting permission, pre-alerts, location button)](https://developer.apple.com/design/human-interface-guidelines/privacy.md)

### iOS limited Photos library and PHPicker

Choosing items in a trusted picker replaces a permission decision with a selection the person was making anyway. An owner selecting 'send these two notes' needs no separate approval step.

[Apple developer: enhanced privacy in Photos (limited library, PHPicker)](https://developer.apple.com/documentation/photokit/delivering-an-enhanced-privacy-experience-in-your-photos-app) · [WWDC20: Meet the new Photos picker](https://developer.apple.com/videos/play/wwdc2020/10652/)

### iOS 18 Contacts limited access and Contact Access Button

The system, not the app, searches the private store and shows matches that only the person sees; one tap releases one item. This is close to our 'agent finds something exists, owner releases one item' flow, with the search done by a trusted component.

[WWDC24: Meet the Contact Access Button](https://developer.apple.com/videos/play/wwdc2024/10121/)

### Android runtime permissions

Two repeated denials end the asking, and unused grants expire on their own. Both protect owners from repeat prompts and from forgotten standing access.

[Android: request runtime permissions (ask in context)](https://developer.android.com/training/permissions/requesting) · [Android 11 permissions: one-time, deny twice, auto-reset](https://developer.android.com/about/versions/11/privacy/permissions) · [Android: location accuracy approximate vs precise](https://developer.android.com/develop/sensors-and-location/location/permissions)

### iOS App Privacy Report

A periodic record of what was actually accessed lets an owner approve broadly up front and check later, which is cheaper than approving each use.

[Apple Support: About App Privacy Report](https://support.apple.com/en-us/102188)

### Apple Ask to Buy and Screen Time requests

Approve-from-a-message with preset durations is about as cheap as review gets. Re-asking only when the approved thing materially changes keeps old approvals valid.

[Apple Support: Ask to Buy](https://support.apple.com/en-us/105055) · [Apple child safety guide: approve purchases and Screen Time requests](https://support.apple.com/guide/child-safety/approve-childs-purchases-downloads-requests-dq4vly6fq1je/web)

### Google OAuth granular consent and incremental authorization

Splitting a combined request into checkboxes lets the owner say yes to part of it. Requesters (agents) must handle partial grants gracefully.

[Google: how to handle granular permissions](https://developers.google.com/identity/protocols/oauth2/resources/granular-permissions) · [Google OAuth best practices: incremental authorization](https://developers.google.com/identity/protocols/oauth2/resources/best-practices)

### GitHub fine-grained personal access tokens with organisation approval

A daily batch email with bulk actions is a concrete pattern for rare, cheap review. Requiring a justification and an expiry in the request moves work from approver to requester.

[GitHub docs: managing fine-grained token requests (daily email, bulk)](https://docs.github.com/en/organizations/managing-programmatic-access-to-your-organization/managing-requests-for-personal-access-tokens-in-your-organization) · [GitHub docs: managing personal access tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

### GitHub returns 404 instead of 403 for private resources

Refusing in a way that does not confirm existence is a deliberate choice. Our system needs an explicit rule for when a 'no' may reveal that something exists.

[GitHub REST docs: 404 for existing private resources](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api)

### Opal

Access that ends when the task (ticket) closes is a better default than a clock. A request API for AI assistants already exists in this category.

[Opal docs: access request FAQ (reason, duration, ticket-bound expiry, MCP)](https://docs.opal.dev/docs/end-user-faq) · [Opal docs: Slack integration](https://docs.opal.dev/integrations/slack)

### ConductorOne (C1)

Putting the requester's answers into the notification itself is what makes approval from a chat message possible.

[C1 docs: interact with C1 via Slack](https://www.conductorone.com/docs/product/admin/slack-application/)

### Indent (on-demand access, now part of incident.io)

Approval rules that read live context (is this person on call, in this incident) remove most human review. Our analogue: auto-grant when the requester is on the same project or meeting.

[incident.io + Indent: on-call access from Slack, auto-revoke](https://incident.io/blog/indent) · [Tailscale blog: on-demand access with Indent](https://tailscale.com/blog/indent)

### Okta Access Requests

Free-text requests mapped to a catalogue fit agent-originated requests. Whether requests themselves are visible to others is a separate privacy choice.

[Okta: request creation and approval](https://help.okta.com/en-us/content/topics/identity-governance/access-requests/ar-request-create.htm) · [Okta: submit requests from Slack](https://help.okta.com/en-us/content/topics/identity-governance/access-requests/ar-submit-request-slack.htm)

### Lumos AppStore pre-approvals and time-based access

Use the record of past decisions to find where review adds nothing and convert it into a rule. That is how owner review can become rare.

[Lumos docs: setting up pre-approvals](https://docs.lumos.com/for-admins/appstore/setting-up-pre-approvals) · [Lumos docs: AppStore settings (discoverability, time-based access)](https://docs.lumos.com/for-admins/appstore/appstore-configuration-settings)

### Epic 'Break-the-Glass'

Allowing access immediately but demanding a reason and notifying the owner or auditor afterwards replaces approval with accountability. That fits urgent, low-frequency needs where waiting for a busy owner costs more than the risk.

[University of Iowa Health Care: Break-the-Glass](https://epicsupport.sites.uiowa.edu/epic-resources/break-glass) · [Central Michigan Univ. HIPAA guidance: Epic's Break the Glass](https://www.cmich.edu/docs/default-source/presidents-division/general-counsel/hipaa/hipaa-guidance-btg.pdf?sfvrsn=f1820735_4)

### Glean permission mirroring

Mirroring source permissions is the industry baseline. It gives no path from 'relevant thing exists' to 'ask its owner', which is exactly the gap our design fills.

[Glean docs: core security principles](https://docs.glean.com/security/security-principles) · [Glean docs: how Glean accesses information](https://docs.glean.com/user-guide/assistant/how-glean-accesses-info)

### Microsoft 365 Copilot: oversharing, Restricted Search, sensitivity labels

AI search turned years of loose sharing into a real leak ('oversharing'), because what was technically reachable became easy to find. The VIEW-without-EXTRACT pointer is a shipped version of our 'pointer' reduced form.

[Microsoft Learn: Copilot data, privacy and security](https://learn.microsoft.com/en-us/microsoft-365-copilot/microsoft-365-copilot-privacy) · [Microsoft Learn: Restricted Content Discovery](https://learn.microsoft.com/en-us/sharepoint/restricted-content-discovery) · [Microsoft Learn: Purview considerations for Copilot (EXTRACT right)](https://learn.microsoft.com/en-us/purview/ai-m365-copilot-considerations) · [Microsoft Tech Community: mitigate oversharing](https://techcommunity.microsoft.com/blog/microsoft-copilot-blog/mitigate-oversharing-to-govern-microsoft-365-copilot-and-agents/4448744)

### Claude Code permission prompts and rules

Turning one approval into a saved rule is the main way prompts become rare. Offering a rule only when its full scope can be shown keeps people from approving more than they saw.

[Claude Code docs: configure permissions](https://code.claude.com/docs/en/permissions)

### ChatGPT agent confirmations and Watch Mode

Confirmations are trained behaviour measured by recall, so some will be missed. Hard enforcement outside the model is needed for owner-data disclosures.

[OpenAI ChatGPT agent system card: user confirmations, Watch Mode](https://deploymentsafety.openai.com/chatgpt-agent/user-confirmations)

### MCP elicitation

There is already a protocol path for an agent to pause and ask a human. A URL-mode style hand-off could send the owner to a trusted page to release information without it passing through the requesting agent.

[MCP specification 2025-11-25: Elicitation](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation)

### HumanLayer

Asking a busy person is itself a cost with social risk, so whether an agent may contact an owner at all may need its own permission.

[HumanLayer SDK documentation (archived)](https://github.com/humanlayer/humanlayer/blob/99abe673/humanlayer.md) · [Launch HN: HumanLayer (founder's account)](https://news.ycombinator.com/item?id=42247368)

### Double opt-in introductions (etiquette and OptIntro)

Revealing only after both agree protects the person who would otherwise be put on the spot. It suits 'someone may want what you have' matches where neither should learn the other's interest unilaterally.

[AVC (Fred Wilson): The Double Opt-In Introduction](https://avc.com/2009/11/the-double-optin-introduction/) · [OptIntro: privacy-focused introductions](https://optintro.com/)

### Joined Net (agent-to-agent double opt-in)

The closest existing product to agent-mediated discovery. The page marks matching and double opt-in as 'where we're going', not shipped.

[Joined Net product page](https://www.joined.ai/joined-net)

## Further reading

[Android Permissions: User Attention, Comprehension, and Behavior](https://cups.cs.cmu.edu/soups/2012/proceedings/a3_Felt.pdf) — Up-front lists of permissions are ignored; asking all at once produces approval without understanding.

[How to Ask for Permission](https://www.usenix.org/system/files/conference/hotsec12/hotsec12-final19.pdf) — Direct decision tree for when to ask an owner at all versus auto-grant or grant through their own action.

[How Polymorphic Warnings Reduce Habituation in the Brain](https://dl.acm.org/doi/10.1145/2702123.2702322) — Repeated identical approval prompts stop being read almost immediately; keep prompts rare and varied by content.

[Trained to Accept? A Field Experiment on Consent Dialogs](https://dl.acm.org/doi/10.1145/1753326.1753689) — Approval requests that look like routine dialogs will be clicked through; they must look and read like a specific decision.

[Android Permissions Remystified: A Field Study on Contextual Integrity](https://files.usenix.org/s3fs-public/cdn/sec15-paper-wijesekera.pdf) — Owners object to disclosures they did not expect in the current context; visibility of the requester's activity matters.

[The Feasibility of Dynamically Granted Permissions](https://arxiv.org/abs/1703.02090) — Supports learning each owner's rules from their past answers and asking only on uncertain cases.

[Follow My Recommendations: A Personalized Privacy Assistant for Mobile App Permissions](https://www.usenix.org/conference/soups2016/technical-sessions/presentation/liu) — A short setup questionnaire can set most of an owner's policy, leaving few live decisions.

[Exploring Reactive Access Control](https://pdl.cmu.edu/PDL-FTP/Storage/mazurek-chi11-2.pdf) — Closest study to our model: owners decide when someone asks rather than writing policy up front.

[Real Life Challenges in Access-control Management](https://users.ece.cmu.edu/~lbauer/papers/2009/chi09-management.pdf) — In an organisation, the owner of information is not the only party with a say; delegation and routing matter.

[Privacy as Contextual Integrity](https://digitalcommons.law.uw.edu/wlr/vol79/iss1/10/) — Framework for deciding which flows from an owner's store to a coworker are expected and can be auto-granted.

[Personal Privacy through Understanding and Action: Five Pitfalls for Designers](https://www.ocf.berkeley.edu/~jeffh/docs/puc2004-five-pitfalls.pdf) — Argues for decisions made in the course of action and for a coarse 'off' control, plus visibility of what actually flowed.

[Who Gets to Know What When: Configuring Privacy Permissions in an Awareness Application](https://research.ibm.com/publications/who-gets-to-know-what-when-configuring-privacy-permissions-in-an-awareness-application) — Workplace evidence for group- and time-based defaults (team, working hours) instead of per-item decisions.

[Social, Individual & Technological Issues for Groupware Calendar Systems](https://cmci.colorado.edu/~palen/Papers/CHI99.pdf) — Shows both the value and the social cost of coworkers seeing each other's schedules; derived forms like free/busy sit in between.

[Analyzing Facebook Privacy Settings: User Expectations vs. Reality](https://conferences.sigcomm.org/imc/2011/docs/p61.pdf) — Standing sharing settings drift toward oversharing; defaults dominate, so ours must be narrow.

[A 'Nutrition Label' for Privacy](https://cups.cs.cmu.edu/soups/2009/proceedings/a4-kelley.pdf) — A fixed, scannable summary of what a grant includes could make each owner decision fast.
