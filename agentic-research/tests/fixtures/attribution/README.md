# Citation regression cases

These twelve OpenRouter responses were held out for the first evaluation of 74ac410. They are now development fixtures. Each keeps model, completion status, exact answer and URL annotations. Two uncited annotation URLs omit a Cloudflare challenge token (3B) and referral parameter (5A). We omitted request IDs, reasoning and tool logs. Never treat model text as evidence.

The six pairs cover Voyager dates, Gaia data releases, gravitational waves, Python quotations, climate and Nobel references. Quick answers are 1B, 2A, 3A, 4B, 5A and 6B. The others are Standard. frozen-annotations.json fixes the original answer hashes and the line, anchor and URL for each expected link. The Nobel caption leads remain deliberately unmatched. Do not remove them from the denominator.

controls.json and reviewer-key.json cover eight hand-written cases. Replay each clean and with an unrelated uncited annotation. These are paired variants. The key permits abstention on missing or ambiguous markers.

Run from agentic-research with `python3 -B -m unittest discover -s tests`. The test_structural module exposes replay() and controls(noise=False) with case, expected, emitted and correct counts. See ../openrouter for the earlier benchmark.
