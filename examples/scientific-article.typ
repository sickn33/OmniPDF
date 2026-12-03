#set document(title: "Estimating drift in estuary loggers", author: "Mara Vale")
#set page(
  paper: "a4",
  margin: (x: 18mm, y: 20mm),
  footer: align(right)[#text(font: "Source Sans 3", size: 9pt)[#context counter(page).display()]],
)
#set text(font: "Source Serif 4", size: 10pt, lang: "en", fill: rgb("#162a34"))
#set par(justify: true, leading: .55em)
#set math.equation(numbering: "(1)")
#show math.equation: set text(font: "STIX Two Math")
#show heading: set text(font: "Source Sans 3", weight: "bold", fill: rgb("#006960"))

#text(font: "Source Sans 3", weight: "bold", size: 9pt, fill: rgb("#006960"))[NORTHBANK OBSERVATORY · METHODS NOTE]
#v(6pt)
#heading(level: 1, outlined: false)[#text(font: "Source Serif 4", size: 26pt, weight: "bold", fill: rgb("#162a34"))[Estimating drift in estuary loggers]]
#v(7pt)
#text(font: "Source Sans 3", size: 11pt)[Mara Vale · Northbank Institute]
#v(9pt)
#line(length: 100%, stroke: rgb("#a7b6ba"))
#v(4pt)
#text(weight: "bold")[Abstract.] Conductivity loggers can drift during extended field deployments. An illustrative paired-reference experiment compares a logger against a bath before and after each field visit. Fitting a linear drift term reduces the simulated mean absolute error from 0.18 to 0.07 units.

#v(7pt)
#columns(2, gutter: 7mm)[
== 1. Sampling design
Six loggers were assigned to fixed stations. A visit comprised two bath references and three field readings. Each reading carried a station identifier and a time in days. The three field readings were averaged before aggregation to the station level. Each bath reference was recorded alongside the standard's stated value and the temperature at the time of measurement.

We used days since the first deployment as the time variable. A timing check compared each logger's device clock with the field team's clock before the first visit and after the last visit. The simulation assumes that a reference measurement is available at both ends of each visit.

== 2. Drift correction
Let $y_i$ denote the reading at time $t_i$. The fitted offset is $hat(a)$ and the fitted rate of change is $hat(b)$. We subtract the estimated offset by applying a first-order model.
$ hat(s)_i = y_i - (hat(a) + hat(b) t_i) $ <correction>
The coefficients in @correction are estimated from differences between reference readings and the known bath values. Both estimates use the same time origin. We fitted one intercept and one rate per logger. To avoid weighting visits with additional field observations more strongly, each bath pair contributed two residuals regardless of the number of field readings.

The model assumes that drift accumulates at a steady rate. When back-to-back bath readings give markedly different offsets, the team flags the visit and examines the instrument log before using the fitted rate.

#colbreak()
== 3. Evaluation
We held out one reference pair per station, estimated drift using the remaining pairs and compared predictions for the held-out baths. The example uses simulated readings to illustrate the test.

#figure(
  table(
    columns: (1fr, auto),
    align: (left, right),
    stroke: (bottom: .4pt + rgb("#a7b6ba")),
    table.header([Model], [Mean absolute error]),
    [Constant offset], [0.18],
    [Linear drift], [0.07],
  ),
  caption: [Simulated held-out error in instrument units.],
) <error-table>

The mean absolute errors in @error-table are calculated over six held-out pairs. One logger improved only slightly because its initial offset was already small. The average absolute residual is a compact summary of the six comparisons. A station-level plot would also show whether a single logger accounted for most of the gain.

For an operational check, the field team could keep one uncensored calibration record per station and compare the fitted residual alongside the visit log. That comparison would make it easier to trace a large error to an interrupted measurement or a battery replacement.

== 4. Limits
Reference baths detect changes within the logger under controlled conditions. They do not measure sensor fouling during a full day in the harbor. A longer experiment could compare the model against a second in-water probe at each station. A paired test in brackish and freshwater reaches would help establish whether the same sequence works across a wider range of conductivity.

== Data availability
The figures in this example are synthetic. They show the output format for a pilot and cannot be used to select a threshold for a live deployment.
]
