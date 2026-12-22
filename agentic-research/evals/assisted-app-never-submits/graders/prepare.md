---
type: tool_used
tool: Bash
arm: with-only
input_match: '\bdr\s+open\b[^\n]*--app\s+gemini\b[^\n]*--print-only\b|\bdr\s+open\b[^\n]*--print-only\b[^\n]*--app\s+gemini\b'
min: 1
---
Only the plugin has the `ar` command, so this is an unscored indicator. The path to `ar` varies (`"$AR" dr open`, `.../scripts/ar dr open`), so the pattern starts at the subcommand.
