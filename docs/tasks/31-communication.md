# Task 31: Communication of the management - DONE

Built on 2026-12-18 as the dashboard **Comunicación** (`dashboards/communication`, key `communication`,
migration 0049). Design: `docs/superpowers/specs/2026-12-18-communication-design.md`; plan:
`docs/superpowers/plans/2026-12-18-communication.md`; the five proposals it came from:
`docs/design/comunicacion-2026-12/index.html` (A and B were chosen).

## What was built

- **Accounts** of the municipality and of the mayor (Instagram, Facebook, X, TikTok, YouTube, other). One with
  posts is made inactive, not deleted.
- **Posts** with the figures copied from each network's own statistics (reach, impressions, likes, comments,
  shares, saves, link clicks, and the day they were copied). By hand, or from a spreadsheet (`imports.py`: an
  account is found by name and never created; a known address fills what was missing and follows the file's
  conflict option). The normalised address is the identity of a post. A text that names somebody of the
  registry or of the staff list is refused. Never a comment nor who reacted.
- **Achievements:** candidates computed on read from the dashboards (`DashboardModule.achievements`: Projects
  finished; and `platform/achievements.py`: a target met by any dashboard's indicators). A row exists only
  when somebody links it to a post, dismisses it or writes it by hand. Told, untold and dismissed are derived,
  never stored.
- **Summary:** weekly posts of each account, days since the last post, a light and four indicators
  (posts, interactions, interaction rate, achievements told). The year in three lanes by month and the list of
  what is still to be told.
- Whoever has Communication sees the titles and dates of the achievements of every enabled dashboard.
- **Never public, never to the assistant:** its indicators are not `aggregate`; `test_never_public.py` and a case of
  `tests/platform/ai/test_context.py` keep the text of a post out of the page, the reports, the open data and the context.

Still out, on purpose: reading the networks by API, publishing from the platform, writing posts with the AI,
a balance by area and a report of its own (proposals C, D and E). The model does not prevent them.

The rest of this document is the brief as it was written.

## Task description

The mayor's team and the press office want to know whether what the municipality and the mayor publish goes out
at the pace and reach they planned, and which achievements of the management were not told yet. The platform
already has the second half (projects finished, targets met); the networks have the first. Crossing them is
the value.

## How to judge completion

- A post is loaded by hand and from a file, its figures are corrected, and it is linked to an achievement, which
  then counts as told.
- The summary shows the weekly posts of each account and flags an account that went silent.
- A viewer sees everything and changes nothing; another municipality sees none of it.
- Nothing of a post reaches the public page, a report, the open data or the assistant's context.
- The gates of `docs/tasks/todo.md` are green, and the screens were looked at in both themes.
