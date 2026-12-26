# Covers and illustrations

Pictures are optional. Add them when the user asks, or offer a cover once when the report is for other people. A picture sets the subject and the mood. It never carries a fact, and the report must be just as clear without it.

Every picture is horizontal and black and white, or one colour and white. The page removes other colour, and it lays the title and the answer over the lower left of the cover, on a sheet of paper that leaves at least 70% of the picture visible. So keep the subject in the upper right two thirds, and the lower left quiet.

## 1. Write the brief

1. **Reader and decision.** Who opens this, and what do they have to decide?
2. **The detail.** Find one concrete thing in the research that belongs to this subject only: an object, a place, a tool, a moment. "Energy" is a topic; a lit window at the end of a long power line is a detail. Skip light bulbs for ideas, handshakes, robots, glowing networks and city skylines.
3. **The idea, in one sentence.** It must predict a visible choice: "The report is about what one house pays, so one small house stands under the whole line."
4. **The look.** One named style for the whole set, or a source the user gives.
5. **Keep and avoid.** Three things every picture shares, such as light, tone and horizon. Then what must not appear: words, numbers, logos, real people's faces, and anything that looks like a chart or a map. A row of houses of rising height reads as data.

Tell the user the idea and the style in one line, then make the cover first. Draw the others only when the cover works.

**Section pictures.** One per section at most, and only where a scene explains the heading. High water that stays after a storm suits "The shock became the new level". Two in a report are usually enough. Repeat one object from the cover so that they read as a set.

## 2. Choose a style

Start with one of the two print styles, which you draw yourself as SVG. Take the patent drawing when the detail is an object or a technology, and the woodcut when it is a person, a place, money or a mood. Use one of them for the whole report.

| Style | What makes it | Suits |
|---|---|---|
| Patent drawing | Black line on light grey, two or three line weights, parallel shading on round parts, hatching where a part is cut through, parts shown apart or from two sides; no figure letters | Objects, devices, technology; a default |
| Woodcut | A solid black field with a few white shapes cut out of it, slightly uneven edges, no greys, large empty areas | People, places, money, daily life; a default |
| Fine engraving | Tone from very fine lines that swell, taper and follow each surface, a full range from deep black to paper white, one light source, real materials with signs of use; needs Codex or Antigravity | Scenes and materials that need depth |
| Paper cut | Flat layers with soft edge shadows, a sky in bands, four to six greys | Light subjects, when Claude draws |
| Near Twins engraving | One object on a dark plate, washes under broken cuts. Comes in daylight and lit from behind | A report with one telling object; pairs that contrast before and after, or off and on |
| Line engraving | Parallel ink lines whose weight makes light and shade, white paper | History, science, long reads |
| Poster | Three or four flat greys, large geometric shapes, one object cropped or oversized | Swiss pages, short briefs |
| Halftone print | Two greys that overlap, halftone dots, slight grain | Culture, essays, informal reports |
| Photographic | One real object, one light source, plain background; needs Codex or Antigravity | Products, places, materials |

**For a print style, look at real prints first.** Find one to four from the subject's own field and time, open the scans, and borrow how they are drawn: how a coil is shaded, how a lamp becomes three white shapes. Patent sheets are on Google Patents. For woodcuts, start with Félix Vallotton's prints, in museum collections that mark works as public domain. Name the main one under `reference`. If you can't open any, say so instead of naming one.

**When the user gives a source**, such as a painting or an old scientific plate, it sets the look. Name one relationship to borrow, such as "a low horizon under a very large sky", and one thing to leave behind. Make a new picture: never trace the source or copy its composition whole. Don't imitate a living artist by name; describe the qualities instead. Record the source under `reference`, with its licence if you know it. To put the source itself on the cover, its licence must allow it.

## 3. Make it

Use the maker that the user or `report.pictures` named. Otherwise draw one of the print styles yourself. Use Codex or Antigravity for a style that needs fine tone and texture, which a drawn SVG can't give.

**Draw it as an SVG.** Best for objects, landscapes, symbols and patterns. Write a short script that computes the shapes, so that lines meet and repeated parts match. Use a `viewBox` of `0 0 1800 900` for a cover and `-800 0 3200 640` for a section, with the subject between 0 and 1600 and only ground, or a line that runs through, on either side. Build from back to front, with a large quiet area and one focus. No `<text>`, scripts, web fonts or links to other files. Aim for under 200 KB.

**Near Twins engraving.** Draw one object as an SVG with a transparent background, clean edges and good midtones: gradients from dark to light grey, highlights near white. Leave room around it. Grey becomes warm ink, and a coloured part keeps its colour as a second pigment, so tint one thing at most; in a report that colour becomes grey. Then:

```sh
sh "$AR" picture meter.svg pictures/cover --engrave both --no-paper
```

It writes `cover-daylight.jpg` and `cover-backlit.jpg` with every shape in the same place. `--no-paper` leaves out the cream border, because the report page is the paper; keep the border for a plate shown by itself. Use one as the cover. For a section, draw another object of the same kind on a wide, low canvas, about 12 by 5. Judge the plate, not the drawing, and add midtones if it looks flat. A picture made elsewhere works too, if its background is transparent. The effect comes from Gleb Kalinin's *The Near Twins*, after John Emslie's *Comparative Magnitudes of the Planets*; credit Emslie under `reference`.

**Codex or Antigravity.** Best for scenes, materials and light. `ar picture` lists which are installed. Write the brief to a text file: purpose and proportions (at least 3:2 for a cover, 5:2 for a section), subject and scene, composition and light, line and tone, what to avoid. Say that it is black and white, that the lower left of a cover stays dark and quiet, and that there are no words, numbers or frames. For a mechanism, describe how the parts hold each other, or it may come out impossible. Then:

```sh
sh "$AR" picture brief.txt pictures/cover --with codex
```

It uses the user's own sign-in, never an API key, and counts against their plan's limits, so ask for one picture at a time. Codex can write only to a temporary folder. Antigravity may make more than one picture and use more of the limit. The command prints the saved path. It takes a minute or two.

If neither fits, give the user the brief to use elsewhere.

## 4. Look at it

Render the picture and open it, large and at 200 px wide. A picture that will be cropped needs room at the top and bottom. Check that the subject is recognisable, lines join, nothing floats, no stray letters appear, and it can't be read as data. Fix it and look again; a first drawing is rarely right.

## 5. Put it in the report

```json
{
  "schema": "agentic-research/pictures@1",
  "idea": "One lit window at the end of a long power line: the report is about what that house pays.",
  "style": "Woodcut, white cut out of solid black",
  "made_with": "Claude",
  "reference": {"title": "…", "creator": "…", "licence": "Public domain", "url": "https://…", "borrowed": "the low horizon"},
  "cover": {"file": "pictures/cover.svg", "alt": "What the picture shows", "focus": "50% 84%"},
  "sections": [{"section": "The section's exact heading", "file": "pictures/high-water.svg", "alt": "…"}]
}
```

```sh
sh "$AR" report findings.json out.html --pictures pictures.json
```

`reference`, `cover`, `sections`, `focus` and `colour` are optional. `"colour": "#c32c1c"` prints the pictures in that colour and white: it takes the place of all black, and of the page's accent when text in it stays readable. Draw in black and white all the same, and check that no black shape needs a black ground to be seen.

For a slight parallax, end the SVG with top-level groups from back to front, each with `data-drift="ACROSS DOWN"`: how far it moves while the picture scrolls by, in percent of its size, 12 at most. Distant things drift down (`0 10`), near ones up (`0 -2`). Shapes that touch belong in one group, and the drawing must also look right standing still, as it does in print, with reduced motion and in browsers without scroll timelines. See `examples/electricity-prices-europe/pictures/woodcut-cover.svg`.

 `focus` is the point that must survive cropping, since the cover is cropped to about 2:1 and a section picture to between 5:2 and 5:1. A section picture spans the page and takes the place of the rule above its section, so its ground, and any line that leaves the subject, must reach both edges. A shortlist takes a cover only, and the catalogue takes none. SVG, PNG and JPEG are embedded, up to 2 MB each. The page labels the cover as an illustration and names who made it.

Then check the layout again. On a phone, the answer must still begin on the first screen, and on every width the sheet must leave the subject in view.
