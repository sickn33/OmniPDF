# Branded and data-driven authoring

Use a Markdown profile for the document's genre. Apply a theme for the visual treatment, a brand for project defaults, and a brief to record acceptance requirements. The same manuscript can be rendered with different brands.

## Build the campaign example

From the OmniPDF runtime directory:

```sh
"$OMNIPDF_PYTHON" -m pip install PyYAML
"$OMNIPDF_PYTHON" scripts/typeset.py examples/marketing/base/report.md campaign.pdf \
  --profile report --theme editorial \
  --brand examples/marketing/brand-editorial.yaml \
  --brief examples/marketing/brief.yaml --keep-work campaign-work
```

Open the PDF, QA JSON and page proofs. The editable sources include a baseline and a later revision, each with a bar chart, a weekly trend and an allocation bridge. Use `examples/marketing/revision/report.md` and a fresh output name for the revision. Use `--brand examples/marketing/brand-classic.json --theme classic` to compare visual treatments on identical source. The data and organizations in this example are synthetic.

## Themes and brands

Honor the supplied palette or brand file. Otherwise choose a theme for the genre, audience and print constraints. Use `--theme auto` to select by profile, or name the theme explicitly. For example, `--profile report --theme auto` selects `executive`, while `--profile report --theme financial` suits an investor letter. [Full profile mapping](typeset-profiles.md#choose-a-theme)

| Theme | Palette and use | Structural style |
| --- | --- | --- |
| `bw` | Pure black (`#000000`) on white (`#ffffff`) for laser printing, fax and archival hard copies. | `monochrome` |
| `grayscale` | Charcoal and graphite tones for monochrome reports that need tonal hierarchy. | `monochrome` |
| `classic` | Neutral treatment for general-purpose and large-print documents. | `executive-band` |
| `executive` | Navy and teal for board briefs, leadership reports, slides and invoices. | `executive-band` |
| `financial` | Warm paper and claret for investor letters, earnings reports and financial reviews. | `masthead` |
| `consulting` | Deep navy and blue for management consulting decks and strategic analyses. | `executive-band` |
| `swiss` | Crisp white, vermilion and sans serif type for modern CVs, product briefs, posters and operational memos. | `swiss-grid` |
| `technical` | Cool slate, cobalt and sans serif type for engineering manuals, RFCs and API or architecture specifications. | `swiss-grid` |
| `minimal` | Soft carbon on white for understated specifications and portfolios. | `swiss-grid` |
| `nordic` | Snow white and petrol-slate for product strategy, SaaS and ESG reports. | `executive-band` |
| `monograph` | Warm ivory, forest green and serif type for books, essays, theses and long-form research. | `classical` |
| `editorial` | Warm cream and terracotta for magazines, narrative case studies and brand stories. | `masthead` |
| `academic` | White, print black and deep navy with serif type for journals, papers and university theses. | `classical` |
| `magazine` | Cream, bold plum and serif type for cultural features, essays and annual publications. | `masthead` |
| `formal` | White, charcoal and restrained burgundy with serif type for contracts, official letters and legal memos. | `classical` |
| `botanical` | Natural off-white, forest-olive and serif type for sustainability, ESG, hospitality and wellness. | `classical` |
| `architectural` | Warm stone, bronze and sans serif type for architecture, real estate and design studios. | `swiss-grid` |
| `obsidian` | Charcoal and amber for projected slides, pitch decks and portfolios. | `dark-deck` |
| `midnight` | Midnight navy and cyan for screen-first pitch decks, slides and posters. | `dark-deck` |
| `ivory` | Ivory and umber for literary essays and commemorative books. | `classical` |
| `clinical` | White and green for clinical protocols and care guides. | `swiss-grid` |
| `slate` | White and indigo for technical reports and product specifications. | `swiss-grid` |
| `terracotta` | Warm paper and burnt orange for studio portfolios and cultural features. | `masthead` |
| `newspaper` | Newsprint tones and deep red for bulletins and editorial digests. | `masthead` |
| `bordeaux` | Crisp white, warm stone surfaces and deep burgundy with Inter headings and Source Serif 4 body for marketing strategies and editorial business briefs. | `executive-band` |
| `study-guide` | White paper, dark teal headings (`#092630`), Barlow body and pale blue-gray panels for study and review notes. | `study-guide` |
| `evergreen` | Crisp white, deep pine ink and forest emerald accent for ESG reports, clean-tech strategy and private wealth briefs. | `executive-band` |
| `cobalt` | Crisp white, charcoal ink and electric cobalt blue with Space Grotesk and Inter for design systems, product launches and startup memos. | `swiss-grid` |
| `blueprint` | Cool drafting blue-white, Prussian ink and technical blue with Barlow Condensed headings for engineering specs and systems architecture. | `swiss-grid` |
| `sage` | Misty sage paper, deep moss ink and eucalyptus accent with Fraunces headings for wellness, hospitality and culinary guides. | `classical` |
| `parchment` | Warm antique cream, sepia-black ink and Venetian slate-blue with EB Garamond for historical monographs and archival editions. | `classical` |
| `ochre` | Warm sand paper, espresso ink and burnished ochre with Fraunces and EB Garamond for museum catalogues and cultural journals. | `masthead` |
| `vermilion` | Warm rice-paper off-white, sumi ink and deep cinnabar red with Playfair Display for literary magazines and architecture features. | `masthead` |
| `crimson` | Crisp white, zinc ink and authoritative crimson with Barlow Condensed headings for policy briefs, think-tank and risk reports. | `executive-band` |
| `copper` | Warm alabaster, deep charcoal and burnished copper with Space Grotesk and Source Serif 4 for industrial strategy and real estate briefs. | `executive-band` |
| `graphite` | Neutral dark slate charcoal, off-white ink and luminous coral accent for product keynotes, creative dark decks and design critiques. | `dark-deck` |
| `forest-dark` | Deep pine-night canvas, warm off-white ink and luminous mint-emerald accent for climate-tech, biotech and energy pitch decks. | `dark-deck` |
| `plum` | Deep aubergine canvas, pearl ink and soft lavender accent with Playfair Display for luxury lookbooks, agency decks and media keynotes. | `dark-deck` |
| `ocean` | Crisp white, abyssal navy ink and Pacific teal-blue with Barlow and Source Serif 4 for maritime, logistics, travel and climate strategy. | `executive-band` |
| `amber` | Warm cream-white, espresso ink and harvest amber-bronze with IBM Plex Sans and Source Serif 4 for energy, commodities and culinary business plans. | `executive-band` |
| `indigo` | Pure white, midnight ink and royal indigo with Inter and JetBrains Mono for AI, deep-tech, venture capital and fintech memos. | `executive-band` |
| `carbon` | Studio white, jet carbon ink and industrial graphite-blue with Space Grotesk and IBM Plex Sans for hardware, automotive and industrial design specs. | `swiss-grid` |
| `mint` | Crisp white, deep spruce ink and emerald-teal with Inter and IBM Plex Sans for healthtech specs, fintech dashboards and environmental manuals. | `swiss-grid` |
| `signal` | Crisp white, stark black ink and Swiss safety-orange with Barlow Condensed and Inter for safety manuals, wayfinding briefs, changelogs and posters. | `swiss-grid` |
| `vellum` | Fine linen-cream paper, dark walnut ink and Oxford burgundy with Playfair Display and EB Garamond for literary editions and university press books. | `classical` |
| `cypress` | Warm ivory paper, Tuscan charcoal ink and Mediterranean cypress green with Fraunces and EB Garamond for architecture and landscape monographs. | `classical` |
| `gazette` | Warm off-white broadsheet, black ink and press navy-slate with Playfair Display and Source Serif 4 for policy gazettes and regulatory digests. | `masthead` |
| `saffron` | Sunlit cream paper, dark espresso ink and spiced terracotta-gold with Fraunces and Source Serif 4 for travel magazines, culinary and arts annuals. | `masthead` |
| `nocturne` | Deep cosmic indigo-black canvas, starlight ink and electric blue with IBM Plex Sans and Inter for developer keynotes and cloud/AI dark decks. | `dark-deck` |
| `espresso` | Dark roast espresso canvas, warm cream ink and champagne-gold with Fraunces and Source Serif 4 for luxury hospitality and interior design portfolios. | `dark-deck` |
| `inkwash` | Soft pearl-gray paper and strictly achromatic charcoal ink with EB Garamond for refined monochrome books and fine-art catalogues. | `monochrome` |
| `study-warm` | Warm cream paper, deep burgundy condensed headings and soft parchment panels for humanities study guides and exam notes. | `study-guide` |
| `study-slate` | Crisp white paper, deep indigo condensed headings and cool slate panels for STEM study guides and technical review sheets. | `study-guide` |
| `royal` | Pure white, midnight ink and royal violet with Playfair Display and Inter for institutional annual reports and prestige briefs. | `executive-band` |
| `cerulean` | Crisp white, deep slate ink and vivid cerulean-teal with Space Grotesk and Inter for modern SaaS and product strategy briefs. | `executive-band` |
| `glacier` | Ice-white paper, arctic charcoal ink and glacier cyan-blue with Inter and JetBrains Mono for biotech and Nordic technical specs. | `swiss-grid` |
| `terrazzo` | Warm ivory paper, charcoal ink and Mediterranean olive-ochre with Fraunces and Source Serif 4 for interior design and hospitality magazines. | `masthead` |
| `sepia` | Antique cream paper, deep sepia ink and burnt umber with EB Garamond for archival reprints, historical essays and fine editions. | `classical` |
| `burgundy-dark` | Deep oxblood-charcoal canvas, warm ivory ink and rose-gold accent with Playfair Display for luxury brand decks and culinary keynotes. | `dark-deck` |
| `terminal` | Deep carbon-black canvas, crisp off-white ink and phosphor-green accent with JetBrains Mono headings for developer and security dark decks. | `dark-deck` |

With no theme or color overrides, `classic` retains the profile’s established treatment. Bundled fonts are the default. To preview all 60 themes (or filter by `--style` or `--themes`) in a single vector PDF with color swatches and live font specimens, run `"$OMNIPDF_PYTHON" scripts/theme_specimen.py themes-specimen.pdf`.

A JSON or YAML brand file has `schema: 1` and optional `organization`, `author`, `theme`, `colors`, `lang`, `paper`, `running_head`, `logo` and `editorial_preferences` fields. The logo is a local PNG or JPEG relative to the brand file. Set a meaningful organization name for its alternative text. Supply editorial preferences as a list of notes for the reviewer.

Resolution is per field. Explicit options win, followed by Markdown front matter, the brand file, and built-in defaults. Markdown uses `theme`, `author`, `organization`, `lang`, `paper`, `running-head`, `logo` and `brand-colors`. A Markdown logo is relative to the manuscript. CLI overrides include `--author`, `--organization`, `--logo`, `--accent`, `--lang`, `--paper`, and `--running-head` or `--no-running-head`. The chosen profile still determines its supported engine and paper options.

### Custom colors and fonts

Pass requested colors with `--ink`, `--muted`, `--accent`, `--paper-color`, `--surface` and `--border`. Quote hex values in the shell. Publication QA checks embedded PDF fonts and allows the requested families alongside the bundled fonts. Custom trim, margins and body typography can be combined with these options. [Print profile controls](typeset-profiles.md)

Select any of the 16 bundled SIL OFL families directly with `--heading-font`, `--body-font` or `--mono-font`. Choose from Source Serif 4, Source Sans 3, Source Code Pro, STIX Two Math, Noto Sans CJK SC, Noto Sans Arabic, Inter, IBM Plex Sans, IBM Plex Mono, Playfair Display, EB Garamond, Space Grotesk, Fraunces, JetBrains Mono, Barlow and Barlow Condensed. Use `--font-dir` for additional local faces.

Set `ink`, `muted`, `accent`, `paper`, `surface` or `border` with six-digit hex colors. The tool rejects combinations below 4.5:1 for ink, muted text or accents on the paper and surface. The same resolved palette controls chart and themed document colors. A custom CSS stylesheet can change final appearance, so review the PDF when supplying one. In publication mode the QA report records the resolved tokens, brand file and logo hashes where supplied, and the theme hash.

Use JSON when PyYAML is unavailable. These options apply to the Markdown authoring route. A native LaTeX, Typst or HTML project continues to set its appearance in the native source.

Build a report or book title block with an optional `kicker` above the title and a `deck` below the title and any subtitle. A matching opening H1 can carry an explicit anchor for links to the title.

Use fenced Divs to group editorial content in either renderer.

| Div class | Manuscript structure |
| --- | --- |
| `.metrics` / `.kpi` | Nest two or three KPI cards inside the metrics Div. In each card, put the value first and its label in the next paragraph. |
| `.executive-summary` / `.key-finding` | Use a summary for the overall result and a finding for an individual conclusion. |
| `.callout` / `.note` | Set a short aside apart from the surrounding text. |
| `.warning` / `.tip` | Highlight a high-priority caution (`.warning`) or practical guidance (`.tip`) with distinct left-rule framing. |
| `.pullquote` / `.source` | Put the quotation in the first Div and its attribution in a following source Div. |
| `.cover` | Open with a heading and optional deck in a fenced Div. The next block starts a new page. Keep the visible title in one place. |
| `.steps` / `.timeline` | Put an ordered list of actions or dated milestones inside the Div, in reading order. |
| `.checklist` | Put a bullet list of verification or action items inside the Div; renders with ballot boxes in both engines. |
| `.cards` | Nest one Div per card with a short heading and paragraph. Two or three cards share a row when space permits. |
| `.comparison` | Nest two child Divs for a side-by-side comparison (e.g., before/after or option A vs. option B) with top-accented panels. |
| `.tags` | Put each short label in its own paragraph inside the Div. |
| `.two-column` | Nest two child Divs, with the left panel first in source order. |

## Charts linked to original data

Reference a project-relative `*.chart.json` in a standalone Markdown figure. Its Markdown text is the printed caption. The specification provides separate alternative text for the figure.

```markdown
![Qualified enquiries by channel during the pilot.](charts/channels.chart.json)
```

Optional chart fields `headline` and `subtitle` appear above the plot. Use `source` for the credit below it.

A spec has `schema: 1`, `type`, `data`, `data_sha256` and `alt`. It can set `locale` to `en` or `it`, `decimals` to the input's precision, and `unit` to the axis label. `data` names a local UTF-8 CSV underneath the spec directory. Record SHA-256 from the supplied data file. This command works on any supported OS:

```sh
"$OMNIPDF_PYTHON" -c "from pathlib import Path; import hashlib; print(hashlib.sha256(Path('channels.csv').read_bytes()).hexdigest())"
```

| Chart | CSV layout |
|---|---|
| `bar` | `category` followed by one to three named series, one to eight rows |
| `line` | Same columns, two to ten rows in the intended plotting order |
| `area` | `category` followed by one to three named series, two to ten rows in plotting order. Each series fills to zero or to the lowest value when negative values are present. |
| `stacked_bar` | `category` followed by two to five named series of nonnegative values, one to eight rows. Segments follow column order from the base, with the row total above each bar. |
| `stacked_hbar` | `category` followed by two to five named series of nonnegative values, one to 10 rows. Horizontal stacked bars with row totals on the right. |
| `diverging_hbar` | `category` followed by two nonnegative named columns, one to 12 rows. Renders mirrored horizontal bars extending left and right from a shared zero baseline. |
| `waterfall` | `category,value,kind`, three to eight rows, with first and last marked `total` and incremental changes marked `delta` |
| `hbar` | `category` and one named series, up to 12 rows |
| `grouped_hbar` | `category` followed by two or three named series, one to eight rows. Renders clustered horizontal bars with direct labels and a top legend. |
| `lollipop` | `category` and one named series, one to 12 rows. Renders a horizontal stem and dot per category with direct value labels. |
| `bullet` | `category,actual,target,max`, one to 10 rows with `0 <= actual, target <= max` and `max > 0`. Renders qualitative bands, an actual bar and a target marker. |
| `dumbbell` | `category` followed by two named columns (e.g., before/after or min/max), one to 12 rows. Connects start and end dots with a horizontal range bar. |
| `donut` | `category` and one positive named series, two to six slices of at least 2.5% each |
| `candlestick` | `category,open,high,low,close`, two to 14 rows in time order |
| `scatter` | `label,x,y` or `label,x,y,series` (up to three series), two to 30 rows. Accepts optional `x_unit` alongside `unit` for axis labels. |
| `slope` | `category` followed by two named period or scenario columns, two to 10 rows. Connects start and end values with rising, flat and falling slope lines. |
| `heatmap` | `category` followed by two to eight named columns, two to 10 rows. Shades each cell along the theme palette and selects contrast-checked cell labels automatically. |
| `radar` | `category` followed by one or two nonnegative named series, three to eight axes. Renders concentric polygon rings with distinct solid and dashed series outlines. |
| `funnel` | `category` and one strictly positive named series, two to eight rows in stage order. Renders centered stage bars with counts and retention percentages relative to stage one. |
| `box_plot` | `category,min,q1,median,q3,max`, one to 10 rows with `min <= q1 <= median <= q3 <= max`. Renders whiskers, end-caps, IQR boxes and bold median rules. |

Values are finite decimals. A waterfall intermediate or final total must match the preceding sum exactly. Use short category labels and state the actual unit when scaling amounts. Provide a clear alternative description and keep precise values available in the source or a companion table. Sources and specs are separate from the figure so the geometry can be regenerated against the original data.

```sh
"$OMNIPDF_PYTHON" scripts/chart.py build channels.chart.json channels.svg --theme editorial
"$OMNIPDF_PYTHON" scripts/chart.py check channels.chart.json channels.svg --theme editorial
"$OMNIPDF_PYTHON" scripts/chart_specimen.py charts-editorial.pdf --theme editorial
```

Run `check` with the same theme and optional `--accent` used for `build`. The full SVG must match the deterministic export. For an independent pin inside a project, set `chart_data_sha256` in the brief, keyed by Markdown chart path. An authorized change to a pinned dataset calls for an explicit brief revision. Keep the approved brief and original CSV with the job.

Publication QA records each specification, CSV, SVG and theme hash, and checks for the corresponding PDF figure tag and alternative text. With `--keep-work`, the SVG, spec and CSV snapshots are in `omni-assets/`. Use the source spec and CSV layout to rebuild. Review the chart at reading size and check its placement, labels, legibility, data correspondence and caption. The report keeps that review pending until the reviewer records it.

For a graph already exported as a beautiful-mermaid SVG with root `--bg` and `--fg` color roles, normalize its static colors and typography before including it:

```sh
"$OMNIPDF_PYTHON" scripts/mermaid_normalize.py flowchart.svg flowchart-print.svg --theme editorial
```

This route handles graphs with inline color roles and two-color sRGB mixes. Confirm the result in the PDF, especially text wrapping and arrow placement. For data charts, use the CSV route.

## Optional brief

Use JSON or YAML with `schema: 1`. The brief is an acceptance contract for a Markdown build. Providing it enables publication QA.

| Requirement | Evidence |
|---|---|
| `profile`, `lang`, `paper` | Checked for compatibility before rendering. Output stock and catalog language are also checked in the PDF. |
| `max_pages` | Maximum physical page count. |
| `required_headings` | Exact heading text and requested multiplicity in source and body. |
| `required_text` | Required phrases in the extracted body. Repeating an entry requires repeated occurrences. |
| `required_rows` | Ordered cells from a single supported table row. Quote strings such as numeric labels to keep the printed representation. |
| `required_charts` | Paths to generated figures with matching PDF alternative text. |
| `required_images` | Markdown image paths that must produce tagged figures with matching alternative text. |
| `chart_data_sha256` | Expected hashes of independently approved CSV inputs. |
| `audience`, `purpose`, `tone`, `review` | Review tasks. The first three are text. Use a list for `review`. |

QA records each result as `verified`, `unsatisfied` or `review`. It withholds the final output if an automatic requirement fails. It also suggests a review focus for the selected profile and flags very short final lines in identifiable long Markdown prose paragraphs as advisory observations. Keep the brief fixed across revisions unless the requirements change. Work from facts already supplied and record unknown values explicitly.

For final delivery, complete the manual checks listed in the report and use the [delivery verifier](delivery.md).

[Other authoring extensions](authoring-extensions.md) · [Resume a project](project-workflows.md)
