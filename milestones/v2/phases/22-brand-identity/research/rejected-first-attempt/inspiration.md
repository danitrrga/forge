# Inspiration for the three directions

Twenty references, each opened and looked at as rendered. Motion was judged from stills. Each gives a mechanism to take, why it fits, and where it stops being useful.

## Heat

1. **[Temper colour charts](https://www.reddit.com/r/Bladesmith/comments/qaml8u/for_everyone_asking_how_to_temper_by_color_heres/)** (a nineteenth-century chart among them). Take: one continuous strip; each word hangs from its exact point on it by a dotted leader. Fits: a state is a place on a scale, always with its word. Stops: the full scale has yellow and blue, which we do not use.
2. **[Forging colour chart](https://www.servicesteel.org/resources/steel-tempering-colors)**. Take: eleven flat steps, no blend. Sampled, the rose part is `#db4453`, `#c44652`, `#b34852`, `#8c4a4e`. Fits: our rose is real metal, cooling. Stops: the hotter steps are orange and yellow, so "near-white through pink" is our licence, not physics.
3. **[GitHub blame](https://github.com/python/cpython/blame/main/Lib/this.py)**. Take: a thin strip on each block's edge, coloured by age in ten steps, with the key "Older … Newer" once at the top. Fits: heat as recency, already understood by developers. Stops: a coloured left border on a card is a generated-design cliché.
4. **[Hamon on a Japanese blade](https://tokyosnapped.com/japanese-sword-museum/)**. Take: one boundary along the working edge separates two finishes of the same steel; the rest stays plain. Fits: the edge shows how the piece was worked. Stops: the wavy outline is decoration here.
5. **[Mechanical Watch, Bartosz Ciechanowski](https://ciechanow.ski/mechanical-watch/)**. Take: the word in the sentence has the colour of the part in the drawing, so no key is needed; a slider or pause controls each demo. Fits: "working" can carry its own heat. Stops: it uses many hues; we have one scale.
6. **[Blacksmith](https://www.blacksmith.sh)**. Take: the pitch is a two-line diff, `- runs-on` and `+ runs-on`. Fits: forge can show one real line changed. Stops: a developer tool already owns an anvil-like mark, a pixel wordmark and flat yellow. Stay clear of all three.

**Typefaces**
- Special Gothic (`@fontsource-variable/special-gothic`): dense and dark at heading size, like stamped lettering.
- Familjen Grotesk (`@fontsource-variable/familjen-grotesk`): slightly pinched joins, with character at small sizes.
- Radio Canada Big (`@fontsource-variable/radio-canada-big`): sturdy and open, the calmest of the three.

**Colour**

| Role | Light | Ratio | Dark | Ratio |
|---|---|---|---|---|
| ground | `#ECEBEF` | | `#17161B` | |
| surface | `#F8F7FA` | | `#211F27` | |
| ink | `#1D1B22` | 14.36 / 15.97 | `#E9E7EC` | 14.66 / 13.26 |
| second ink | `#5B5764` | 5.91 / 6.58 | `#A39FAD` | 6.96 / 6.29 |
| rule | `#C9C6D0` | 1.42 / 1.58 | `#3A3743` | 1.55 / 1.40 |
| signal: working | `#B8324F` | 4.91 / 5.45 | `#F58AA0` | 7.73 / 7.00 |
| waiting for you | `#8F1F3B` | 7.29 / 8.11 | `#FFE3E4` | 14.88 / 13.46 |
| cooling | `#8C5563` | 4.92 / 5.47 | `#B87C8A` | 5.39 / 4.87 |

Near-white heat cannot show on a light page, so the light scale runs towards deeper colour. That weakens the metaphor and needs a look before it is accepted.

**The card: the quench line.** The bottom edge is a strip in flat steps, one per stage. Cooled steel lies behind the work, one hot step marks where it is, bare edge lies ahead, and a short leader ties the hot step to its word. No glow, no side stripe.

## Line

1. **[Gilbreth process chart](https://www.guindo.com/blog/en/100-years-of-flowcharts/)**. Take: a vertical line where the shape says the kind of step (circle for an operation, diamond for a quality inspection, square for a quantity one, triangle for a component), a code such as G5 sits inside, and a phrase stands beside it. Side lines join at the step that uses them. Fits: almost exactly a fwx phase with its reviews and wave. Stops: too many symbols; two or three are enough.
2. **[Essendon signal-box diagram](https://railgallery.wongm.com/north-williamstown-railway-museum/F152_2820.jpg.html)**. Take: a short rule meets the title at mid-height on both sides; the line is cut into sections, with numbers at the joints. Fits: shows how a line passes through a word. Stops: its colours and 45-degree branches are the transit look to avoid.
3. **[Paris–Lyon graphic timetable](https://badriadhikari.github.io/data-viz-workshop-2021/minards/)**. Take: a stop is a flat stretch, as long as the wait. Fits: time spent waiting for the person becomes visible. Stops: dense crossings suit a wide page, not a card.
4. **[Marey's Trains, Mike Bostock](https://observablehq.com/@d3/mareys-trains)**. Take: the introduction colours the names of two services and the lines match; all others stay dark. Fits: one coloured line for "you". Stops: rotated labels are hard to read.
5. **[Oxide](https://oxide.computer)**. Take: a thin leader with two right angles joins an API request to the machine and stops short of both; a small boxed "FIG. 1" precedes the caption. Fits: one source, real output. Stops: dark ground, green and capital mono labels are Oxide's own.
6. **[USPTO drawing symbols](https://www.uspto.gov/web/offices/pac/mpep/s608.html)**. Take: phantom, projected and hidden lines differ only by dash pattern; colours are given as hatching. Fits: planned, running and skipped without a new hue. Stops: hatching turns to noise at small sizes.
7. **[Wire drawing](https://en.wikipedia.org/wiki/Wire_drawing)**. Take: the wire enters the die thick and leaves thin. Fits: a line could lose weight at each gate. Stops: under 1px of difference nobody sees it.

**Typefaces**
- Overpass (`@fontsource-variable/overpass`): from the road-sign tradition, clear beside a line.
- Barlow (`@fontsource/barlow`, static only): narrow and even, good for labels on a line.
- B612 (`@fontsource/b612`, static only): drawn for cockpit screens, with distinct figures; wide in headings.

**Colour**

| Role | Light | Ratio | Dark | Ratio |
|---|---|---|---|---|
| ground | `#F3F4F1` | | `#121614` | |
| surface | `#FCFCFA` | | `#1B201D` | |
| ink | `#16201C` | 15.13 / 16.26 | `#E6EAE6` | 15.02 / 13.59 |
| second ink | `#55605B` | 5.92 / 6.37 | `#9BA59F` | 7.19 / 6.51 |
| rule | `#C5CBC6` | 1.49 / 1.61 | `#343C38` | 1.61 / 1.46 |
| signal: you | `#A84300` | 5.49 / 5.90 | `#FF9A4D` | 8.68 / 7.85 |

The line itself takes ink or second ink, never the rule colour, which is too faint to carry a state.

**The card: the open border.** The line enters through a gap in the border, meets the title at mid-height, and leaves through another gap. The step's shape sits on it: a circle for work, a diamond for a review. Remove every word and the two gaps still identify it.

## Hallmark

1. **[London Assay Office marks](https://www.assayofficelondon.co.uk/hallmarking/uk-hallmarks)**. Take: the outline gives the metal (oval for silver, cut-corner for gold, house shape for platinum) and the number inside gives the purity; font, case and shield change with each date letter. Fits: outline is the kind, character is the who. Stops: lions, crowns and shields are costume.
2. **[The GOV.UK hallmark key](https://www.gov.uk/government/publications/hallmarking-guidance-notes/hallmarking-is-the-law-guidance-summary)**. Take: thin stepped brackets, each at its own height, number a tight row of marks without touching them. Fits: a row can be explained once, then used bare with its word. Stops: too tall for every card.
3. **[Struck marks, Sheffield 1807](https://www.mozerisfineantiques.com/hallmarks/united-kingdom)**. Take: four separate punches, uneven in depth and angle, each a raised figure in a sunken field. Fits: solid shape with the character cut out. Stops: fake wear or bevels would be pastiche.
4. **[Collectors' seals on a handscroll, The Met](https://www.metmuseum.org/essays/chinese-handscrolls)**. Take: one red, many hands, gathering around the work without covering the horse. Fits: proof that accumulates. Stops: the scatter; ours need a fixed corner and order.
5. **[Heat number on steel plate](https://en.wikipedia.org/wiki/Heat_number)**. Take: an identifier on the object leads to the record of its batch. Fits: a commit or review id is that number. Stops: dot-matrix lettering is a costume.
6. **[U.S. Graphics Company](https://usgraphics.com)**. Take: hierarchy by weight and rule, not size: 14px text, 16px bold title, a hairline under every row. Fits: a dense, light specimen sheet. Stops: its hard offset shadows and colour bars are its signature.
7. **[Printers' marks, New North Press](https://new-north-press.co.uk/printers-mark/)**. Take: several printers share one skeleton, a circle under a "4", and change what is inside. Fits: forge and fwx can share a skeleton and stay distinct. Stops: the orb and cross carry religious meaning.

**Typefaces**
- Besley (`@fontsource-variable/besley`): a Clarendon with strong slabs, close to stamped and printed work.
- Libre Caslon Condensed (`@fontsource-variable/libre-caslon-condensed`): sharp and narrow, for long titles.
- Hepta Slab (`@fontsource-variable/hepta-slab`): even slabs and clear figures; the most mechanical.

**Colour**

| Role | Light | Ratio | Dark | Ratio |
|---|---|---|---|---|
| ground | `#FFFFFF` | | `#141415` | |
| surface | `#F4F4F5` | | `#1E1E20` | |
| ink | `#131314` | 18.57 / 16.89 | `#EAEAEC` | 15.32 / 13.85 |
| second ink | `#5A5A5F` | 6.86 / 6.24 | `#A2A2A8` | 7.25 / 6.55 |
| rule | `#CDCDD1` | 1.59 / 1.44 | `#39393D` | 1.60 / 1.45 |
| signal: brass | `#755800` | 6.66 / 6.06 | `#E2BE4B` | 10.26 / 9.27 |

The ground is neutral on purpose: cream, a serif and brick red together are a generated-design default.

**The card: the unfilled place.** The bottom right corner always holds the same outlines in the same order: maker, assay, date. An earned mark is solid with its character cut out; a missing one stays an empty outline with its word. The gap says what has not been proved.

## Notes

- Ratios are on ground / on surface, computed with the WCAG formula. Rules are decoration and never carry a state alone.
- Every package above was found on npm with the OFL-1.1 licence, and every face was rendered with the same sample text.
- Not reached: patent sheets of whole machines, letterpress beyond a quick look, character art beyond one site, a good open-licence forging photograph, and any recorded motion. The palettes have not been seen on a real card.
