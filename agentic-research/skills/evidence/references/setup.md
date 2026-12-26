# Setup

Everything works without setup. Use this only when the user asks for it.

1. Run `ar config --json`. It lists each setting with its current value, default, choices and whether to ask about it.
2. Say in a sentence or two what happens with the current values. Then ask only about the settings with `"ask": true`, in one go, in plain words, with the default first and marked as recommended. Use a question tool if you have one.
3. Ask whether the choices are for every project or only this one, unless the user already said. Every project is the default.
4. Save only what differs from the default: `ar config set NAME VALUE`, with `--project` for this project alone. To return to a default, use `ar config unset NAME`.
5. Run `ar config` and tell the user what is set and where. Mention that the other settings exist, without listing them all.

If the user names one change, such as "stop blocking me, just warn", make it and skip the questions.

Only the user decides these settings. Don't change one to get past a failed check.
