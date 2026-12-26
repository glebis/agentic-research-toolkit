# Assisted research with a subscription

Use `ar dr open --app gemini --prompt brief.txt --out review --print-only` for offline work. This writes prompt.txt and app.json without launching a browser or touching the clipboard. Use a fresh private directory. The URL in app.json may contain the entire prompt.

For a user-approved handoff, omit `--print-only`. The CLI opens the app without a query and copies the prompt when possible. A provider might submit a query URL immediately. Encoded links for ChatGPT, Claude and Perplexity up to 6,000 characters stay local in app.json. Gemini always uses its base URL. Prefer print-only and manual paste for sensitive work or to guarantee no submission. Never drive the page or send on the user's behalf.

The user checks the prompt, enables Deep Research, presses Send, waits, and exports **with links**. Export controls and prefill behaviour are **unconfirmed: check on first use**.

| App | Export to try |
|---|---|
| Gemini | Export to Docs → File → Download → Markdown. Copying page text loses citation links. |
| ChatGPT | Copy or download the report, then check links survived. |
| Claude | Copy or download Markdown. |
| Perplexity | Export Markdown. |

Inspect at least one link. Save the exact submitted prompt if edited. Run the printed import command with the actual export and an existing vault directory. Then follow [Checking a Deep Research run](deep-research-runs.md). An unopened original remains unknown.

Optional on macOS and Linux, `ar browser start research` creates a dedicated Chrome profile. Use `--profile research` with `ar dr open`, then `ar browser status research` and `ar browser stop research`. Profiles persist under the agentic-research Chrome folder in XDG_STATE_HOME (default ~/.local/state). Set CHROME_BIN for a custom executable. The debugging port can expose signed-in sessions to local processes. Use only on a trusted machine and stop the profile after use.
