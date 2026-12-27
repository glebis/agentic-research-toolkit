# Staged reports

A staged report is a page laid out by hand for one subject: a question and its answer over a full-screen picture, then scenes that each make one point, then the full record. You write the scenes. `ar stage` adds the citations, sources, record, fonts and pictures, and stops when a claim doesn't exist.

```sh
sh "$AR" stage scenes.html findings.json out.html
```

The second file can be findings, a shortlist or a bare evidence ledger; `{{figure}}` and `{{date}}` need findings. [This example](../../../examples/electricity-prices-europe/staged.html) shows a whole page and can be built as it stands.

## 1. Decide before you write

Write these down first, and tell the user the visual idea in one sentence.

1. **The question and the answer.** One question, answered on the first screen in a sentence a stranger would understand.
2. **One visual idea from the material.** Look for an object, a gesture or a document in the research itself, and make it explain something. A report on artists and AI held an embroidery made to refuse AI, so a stitch became the unit for every count. A report on electricity prices runs one wire from the meter to a kitchen lamp, then hangs a lamp on it for every cent. An idea that would suit any other report is the wrong one. Don't reuse the stitch, or its red and grey, for another subject.
3. **What the colour means.** `--mark` stands for one thing on the whole page, such as "a person decides" or "what a household pays", and `--other` for its counterpart. Draw charts about anything else in ink: `:root{--chart:var(--ink)}`.
4. **What can be counted.** One mark is one work, one person, one cent. Say which.
5. **The scenes.** One finding each, five to nine in all. The heading says what the part found, without numbers.

## 2. Find the pictures

Look for real photographs of the thing the text discusses: free licences, then press pictures. Read the terms, save the file beside the page, and credit the maker, the licence and the source in the caption. Say when the photographer is unknown, when the picture is old, and when it shows something other than the work discussed. Press pictures may allow only some uses; tell the user which permissions are needed before the page goes public. In a link, write `)` as `%29`. Show artworks whole. When no photograph shows the subject itself, draw.

**When you draw, draw less.** Use a print style from [pictures.md](pictures.md): a few flat shapes in one colour and white, on a ground that is mostly empty. No textures, gradients, grain or realistic shading. The interest comes from the idea and from a few exact details, such as a chair that turns from white to red where the lamplight crosses it. Draw the cover for the whole screen, with one side left empty for the words, and a second, upright version for phones; show one or the other with your own CSS. Let one thing from the cover return in the charts and the later pictures. Label the drawings as illustrations.

**Keep the detail in the charts.** Simple pictures leave room for richer evidence: a strip of all the countries, small multiples, a line against its starting level. A page of only large marks and headings says too little.

Put a picture where it helps the point, not where the layout has room. The loudest picture belongs to an important scene.

## 3. Write the scenes

The file is an HTML fragment: a `<style>`, a `.cover`, and one `<section>` per scene. No `<html>` or `<script>`.

```html
<style>:root{--mark:#d42a14;--on-mark:#fff;--other:#a9afb2}</style>
<header class="cover veil" style="--focus:70% 40%;--focus-tall:90% 50%">
  <img src="img/cover.jpg" alt="What it shows">
  <div class="words"><h1>The question?</h1><p class="answer">The answer.</p><p class="edition">Research brief · {{date}}</p></div>
  <p class="cap">Photo: name, licence, source</p>
</header>
<div class="intro"><div class="two"><p>What was studied.</p><p>How to read it, and which judgments are ours.</p></div></div>
<section id="first"><h2>What this part found</h2>
  <div class="two"><p>Text with its source.{{cite: claim-id, other-claim}}</p>{{figure: chart-id}}</div></section>
<section class="pale record"><h2>The full record</h2><div>{{record}}</div></section>
<section class="end"><h2>Sources</h2>{{sources}}</section>
```

| Slot | Gives |
|---|---|
| `{{cite: id, id}}` | Raised numbers that link to the sources of those claims |
| `{{figure: id}}` | A chart from `findings.json`, with its numbers and sources |
| `{{marks: 12 on, 3 other \| what they show}}` | Marks to count. Kinds: `on`, `other`, `open` (outline), `unsure` (pale), `cross` |
| `{{record}}` | Every claim, its status and the passages behind it, folded; the ones the text cites come first |
| `{{sources}}` | How well the evidence was checked, and the source list. Required |

| Class | Use |
|---|---|
| `.cover` with `.words`, `.cap` | Add `.top` or `.right` to move the words, `.light` for dark words, `.veil` to darken the picture under them (`--veil` is its angle) |
| `.dark`, `.pale`, `.marked` on a section | Grounds. `.marked` is the mark's own colour: only for a part that is wholly about its meaning. `.plain` drops the space above a section that follows on |
| `.two`, `.three`, `.text`, `.lead`, `.note` | Columns and text sizes |
| `blockquote.q` (`.long`) with `<p>` and `<footer>` | A quotation across the page. The quote marks are added |
| `.said` | A picture beside that person's words, as `figure` and `blockquote.q` |
| `figure.bleed` | A picture from edge to edge |
| `figure.scene.bleed` holding `<h2>` and `<img>` | A picture that fills the screen, with the heading on its quiet top |
| `section.split` (`.flip`) holding `<figure>` and `<div>` | A tall picture on one half, words on the other |
| `.group` holding a `<div>` with `<h3>`, `<p>`, then marks | One row of a chart of groups. `--per-row` sets the marks in a line |
| `figure.band`, with `.ends` for two labels | A whole cut into equal parts |
| `p.big` | One or two huge words, such as "Not found" |
| `.facts` holding `<h3>` and `<ul>` | Short dated facts, `<li><b>Label</b>text</li>` |
| `details.item`, `details.more` | Your own records. `.pick` holds buttons that filter items by `data-kind` |

`--focus` is the point of a picture that must survive cropping, and `--focus-tall` the same on a phone.

Compose the cover so that the words have empty ground in most windows. Where the picture still runs under them, the page gives each line of words a background by itself, in that window only. `--back` sets its colour; without it, it is the cover's ground (`--night`, or `--pale` on a `.light` cover). A `.veil` cover is left alone, so check it with `ar layout`, and add the class `backed` to the cover if its words need the background everywhere.

`--mark-w`, `--mark-h` and `--mark-round` shape the marks. Add your own CSS for a scene the classes don't cover, and draw a diagram as inline SVG. Your own fonts work as `.woff2` files beside the page. Keep charts on a light ground.

## 4. Rules for the content

- **Quotations.** Only real ones, short, with speaker and date. Take the line that changes how the reader sees the subject. English first, the original beside it, and say who translated. Paraphrase the rest of an article. With no good quotation, use none.
- **Doubt.** Draw uncertain cases differently and say why in the caption. Say plainly what was not found, and give it a scene when it matters.
- **Our judgments.** Label sorting and interpretation as ours, so that a reader can disagree.
- **Space.** Separate parts with space. Lines and boxes are rarely needed.
- **Every number has a source.** `ar stage` prints a `review:` line for a section with figures and no source, a picture without a credit, and a claim that is disputed or inferred. Fix it or say why it stays.

Then go on with the layout check and the critique. `ar layout` can't see a face under a heading or a crop that loses the subject, so open every picture.
