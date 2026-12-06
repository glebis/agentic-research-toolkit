# Route selection

| Route | Pick it when | Typical tools | Evidence to bring back |
|---|---|---|---|
| Search API | Discovering relevant pages, project repos, or alternatives | Exa, Tavily, Firecrawl search | Use snippets to find originals, not to support claims on their own. |
| Domain API | A provider owns a structured field you need | GitHub REST, Crossref, OpenAlex | Exact endpoint, field, value, checked date, and what the field means. Resolve scope before comparing values. |
| Direct browser | Official terms are in page context, footnotes, dynamic tables, or supported browser sessions | Claude in Chrome, a logged-in debug browser | Canonical URL and heading, table row, exact relevant text, and date. Verify the effective plan, locale, version, or deadline. |
| Deep Research via API | A user-approved service is available for broad multistep work with sufficient budget | OpenAI Deep Research | Save provider, actual route and run ID. Import it with the verify-report skill; recheck every decision-critical claim. |
| Deep Research via browser | The chosen web app supports it and its account is accessible | ChatGPT, Gemini | Use the app's Deep Research feature, or import a user-supplied export. Record which happened. Handle sign-in through the approved flow. Without access, mark not run. |
| Firsthand accounts | Recent practice, complaints, or demand signals | last30days, public forums | Open the original, verify its timestamp and that the author actually did what is claimed. |

An extraction API such as Firecrawl is another way to read a URL, not another source: give the extraction the same `origin` as the page. If an extraction misses a crucial footnote, inspect the original. Do not send private briefs or material to services outside the permission given for the task.

For a comparison, freeze the same brief, evidence criteria, time budget, and maximum open sources before running either path. Judge supported claims, false confidence, coverage gaps, elapsed time and known cost. Mark unfinished or blocked routes explicitly; do not turn missing data into a zero score.
