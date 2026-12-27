---
name: delivery
description: Turn finished research into a page people want to read. Use when findings, a comparison or a shortlist must be shown, sent or printed as a designed report, brief, visual story or catalogue, when a report needs a cover or illustrations, or when an existing research page needs a design critique or layout check. Not for doing the research, slides, or app interfaces.
---

# Delivery

The facts are settled before this skill starts. It chooses how to show them, looks at the result and fixes it. It never changes a value, a verdict or a caveat. Titles, headings and captions may be reworded as long as the same claims support them. If the facts have no sources yet, check them first with this plugin's evidence skill, or say on the page that they are unchecked.

`AR=<this skill's base directory>/../../scripts/ar`, run with `sh "$AR"`. Save the page beside the research files, and the check's pictures in a temporary folder.

`sh "$AR" config` shows the user's `report.*` settings. Follow them, except where the user asks for something else now. Don't change them yourself.

## 1. Choose a preset

`report.preset` names the preset to use if it can show this file; `auto` leaves the choice to you.

Ask what the reader has to do with the page. If the user named a style, use it. Otherwise choose, and say which you chose and why in one sentence.

| The reader has to | Preset | Command |
|---|---|---|
| Decide between a few options with fixed limits | Swiss: large type, answer first | `ar report shortlist.json out.html --style swiss` |
| Approve what a shortlist recommends (a CEO, CTO, budget owner or client) | Executive summary: one page with the ask first, then the evidence | `ar report shortlist.json out.html --style summary`; write its [`brief`](../evidence/references/shortlist.md#executive-summary-brief) first |
| Understand findings that rest on numbers | Tufte with charts: answer, key numbers, figures, sources in the margin | `ar report findings.json out.html`, see [charts.md](../../docs/charts.md) |
| Read the reasoning beside a shortlist's evidence | Tufte: the same page, with each numeric limit drawn | `ar report shortlist.json out.html --style tufte` |
| Be drawn into a subject and remember it: people, works, places, a story for the public | Staged: a page laid out for its subject, with a full-screen picture, large quotations and things to count | write the scenes, then `ar stage scenes.html findings.json out.html`, see [staged.md](references/staged.md) |
| Browse, filter and compare many options | Catalogue: cards and a table | `ar catalogue shortlist shortlist.json outdir` |
| Look through the claims behind an answer | Claim catalogue | `ar catalogue ledger`; run it with `--help` |

A staged page takes the most work and needs good pictures: real photographs of the subject, or a few spare drawings. Choose it when the user asks for it, when the page is meant for the public, or when the research is about people and what they made. For a quick decision, take a smaller preset.

If no preset fits, write one standalone HTML file by hand: take the styles from the nearest preset, put the answer first and link every figure to its source.

## 2. Show the comparison

Name the one comparison a reader must see to believe the answer. One or two numbers belong in a sentence, and exact lookup belongs in a table. Draw a chart when the pattern matters more than the values. [charts.md](../../docs/charts.md) says which form suits which question and how to write it in `findings.json`. The chart must show the values its title depends on: if a title says something fell, print the value it fell from.

If the `humane` plugin is installed, use `humane:data-visualisation` when the right chart is unclear.

## 3. Add a cover or illustrations, if wanted

With `report.pictures` at `off`, add pictures only when the user asks; for a report that goes to other people, you may offer a cover once. With `claude`, `codex` or `antigravity`, add a cover made that way, and a section picture only where it helps the reader. [pictures.md](references/pictures.md) covers the brief, the styles, and how to make a picture: draw it as an SVG, engrave a drawing in the Near Twins style, or have Codex or Antigravity generate it. Add the result with `ar report … --pictures pictures.json`. A staged page takes its pictures as `<img>` in the scenes and always opens with one, whatever the setting says.

## 4. Check the layout

Skip this if `report.layout_check` is `off`, and say so when you hand over.

```sh
sh "$AR" layout out.html --shots shots
```

It measures the page in print and in nine window shapes in the local Chrome, from a small phone to a wide screen, with a nearly square window among them. It compares every line of text with the pixels behind it. It saves what a reader would see: numbered pictures from top to bottom for desktop and phone, the first screen of the other windows, and the printed pages as a PDF. The grey strip beside a phone picture is outside the page.

Then read every block of text in the pictures yourself: title, answer, date, credit, captions, chart labels. Nothing may cross a letter, and every block must be easy to read at its size. Fix every `error:`. `unreadable text` means that words disappear into what is behind them: move the words or the picture, or give those words a background that follows each line, on a `<span>` and not on the whole block. Use that background only where words and picture collide. For each `review:` line, fix it or say why it stays. If Chrome is missing, tell the user that the layout was not checked.

## 5. Critique the page

Skip this if `report.critique` is `false`.

Open the pictures and the PDF, then follow [critique.md](references/critique.md). Make the most useful change, render again and repeat step 4. One round is enough unless the first read is still wrong.

To solve a design problem, change wording, order, chart form or template. Leave the ledger alone.

## 6. Hand over

Give the user the file. Say which preset you used, what you changed after looking at it, and what you did not check. Pass on any `review:` line that says no person has confirmed a deciding claim. Your critique is one opinion, so offer matters of taste as choices.
