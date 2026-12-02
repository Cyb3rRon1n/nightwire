# Review cards: same size, text in the viewer, my suggestion (2026-12-02)

Owner: "make the review cards easier to see altogether ... when I click on them it'll expand or make them all a set
dimension and have scrolling to read the texts ... a tag or coloured box stating your picks/opinion and why".

## Research (one researcher pass; [V] seen in a source, [I] inference)
- **Scrolling inside cards is the weakest option.** Baymard found that inline scroll areas trap the page scroll and
  make people skip content [V] (https://baymard.com/research-articles/inline-scroll-areas).
- **Uneven amounts of content make a card group harder to scan** (Red Hat card guidelines [V],
  https://ux.redhat.com/elements/card/guidelines). Fixed card heights mean truncating text (Adobe Spectrum [V],
  https://spectrum.adobe.com/page/cards).
- **A "See more" control works on cards** when the card has more than one action (UK SIS design system [V],
  https://design.sis.gov.uk/components/card).
- **Expanding a card in place reflows the whole grid,** which defeats scanning [I].
- **Gallery tools clamp text and open the record for the full text.** Airtable and Baserow do this; their community
  threads show it [V].
- **Scroll regions must be keyboard reachable:** tabindex 0, role region and a label (axe `scrollable-region-focusable`
  [V], https://dequeuniversity.com/rules/axe/4.11/scrollable-region-focusable).
- **AI advice shown before a person's own judgment anchors it** and can lower accuracy (PMC10772030 [V]).
  - Microsoft HAX G11: make clear why the system did what it did [V].
  - Google PAIR: the form and timing of a confidence display change what people do [V].
  - So: label the advice, keep it apart from the buttons, never pre-select, and put the reason behind a click.

## Design
- **Cards:**
  - Same height per row. The title is clamped to 2 lines and the text to 4 lines; Keep, Fix and Reject stay at the
    bottom of every card.
  - A "Read all" button opens the big viewer.
  - Character titles are short ("Mei Lan: bible and sheets"). The approval meaning stays in the text heading.
- **Viewer:**
  - Long text sits in a side panel beside the pictures. On a phone it goes below them.
  - The panel scrolls on its own and is focusable. T shows or hides it.
- **My suggestion:**
  - The tag reads "Claude suggests: keep / needs a fix / reject", in the matching colour, on the card and in the viewer.
  - Clicking it shows the reason. It never pre-selects a button.
  - The data lives in `design-data/review/opinions.json`: `{id or id prefix: {"lean", "why"}}`. The build attaches it
    to `extra.opinion`, and an exact id wins over a prefix.
- **Built after the owner's yes:**
  - The Cast page folds each character; the index, a #slug link or "Open all" opens them. It went from about
    40,000 to 2,000 px.
  - Lab tests, How it's made and Blender stages are always dark, in the Dailies palette and type (homelab-ops).
- **Not done:** the Systems page shows its recent renders below a large empty background.
