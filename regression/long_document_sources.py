"""Generate reproducible, synthetic report, preprint and thesis manuscripts."""
from html import escape
import os
from pathlib import Path
import subprocess


SITES = [
    ("North Quay", "the morning ferry walk", "guide posts at the crossing", "visitors asked which queue reached the crossing", 82, 71),
    ("Foundry Lane", "the narrow eastern gate", "a timed school approach", "wheelchair users reported a tight turn by the gate", 94, 78),
    ("Cedar Point", "the park entrance", "a second temporary sign", "some visitors arrived by the unmarked park entrance", 108, 91),
    ("Museum Court", "the courtyard ramp", "an improved ramp marker", "several visitors followed the museum queue instead", 90, 75),
    ("West Pier", "the exposed boarding area", "a sheltered waiting point", "wind delayed the handover at the pier", 121, 102),
    ("Rail Yard", "the station connection", "a staggered gathering point", "arrivals clustered just after the station announcement", 115, 86),
    ("Market Steps", "the shared market street", "a marked pedestrian bypass", "delivery vehicles briefly occupied the route", 126, 104),
    ("Canal Walk", "the bridge landing", "a marshal at the bridge", "the deck needed a short closure after rainfall", 101, 83),
    ("South Basin", "the bowl-shaped plaza", "a clearer route map", "attendees used two parallel approaches to the station", 96, 77),
    ("Hill Terrace", "the uphill footpath", "a rest point at the first turn", "visitors broke their journey near the first turn", 78, 65),
]


CHAPTERS = [
    ("Route boundaries", "Limiti del percorso", "Délimitation du parcours", "the painted curb", "a temporary departure beyond it", "the street ends at the painted curb"),
    ("Counting windows", "Finestre di conteggio", "Créneaux de comptage", "the agreed ten-minute interval", "an arrival that spans two observations", "the arrival is assigned to its first interval"),
    ("Wait measurements", "Misurazione delle attese", "Mesure du temps d’attente", "the moment a person joins the queue", "a participant who leaves before being served", "an incomplete wait is marked as censored"),
    ("Transfer paths", "Percorsi di interscambio", "Chemins de correspondance", "the route between two entrances", "a participant who uses an informal shortcut", "the observer records both the path and its endpoint"),
    ("Staff handover", "Passaggio di consegne", "Passation des consignes", "the agreed change of observer", "a partial record handled by the relief team", "the relief team signs the copies after reconciliation"),
    ("Equipment logs", "Registro degli strumenti", "Journal des instruments", "the calibration timestamp", "an instrument that fails before its final reading", "the observer records the failure time separately"),
    ("Accessible entries", "Ingressi accessibili", "Entrées accessibles", "the continuous step-free route", "a barrier placed in the approach during the shift", "the barrier is recorded independently from the entry count"),
    ("Shelter capacity", "Capacità delle aree coperte", "Capacité des abris", "the marked boundary of the shelter", "a group waiting outside its footprint", "the two counts are retained as separate observations"),
    ("Schedule variations", "Variazioni di orario", "Variations d’horaire", "the start time displayed to passengers", "a service announcement that changes the schedule", "the announced and observed times remain distinct"),
    ("Missing observations", "Osservazioni mancanti", "Observations manquantes", "the opportunity to make a reading", "an observation prevented by a visible obstruction", "the count remains missing rather than zero"),
    ("Entry reconciliation", "Riconciliazione degli ingressi", "Rapprochement des entrées", "the paired station totals", "an entry attributed to different routes by two observers", "the disagreement is sent to the adjudication record"),
    ("Interpreting results", "Interpretazione dei risultati", "Interprétation des résultats", "the set of observations included in the decision", "a session omitted under the declared criteria", "the report lists each exclusion and its recorded reason"),
    ("Archival transfer", "Trasferimento in archivio", "Transfert aux archives", "the release copy and revision ID", "a replacement received after the formal review", "the replacement receives its own version and record"),
]


def chart_svg(path, sites):
    width, height = 780, 304
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="780" height="304" fill="#ffffff"/>',
             '<g font-family="Source Sans 3, sans-serif" font-size="16" fill="#1e3549">']
    for i, (name, _, _, _, planned, actual) in enumerate(sites):
        y = 17 + 27 * i
        lines.append(f'<text x="0" y="{y + 15}">{escape(name)}</text>')
        lines.append(f'<rect x="144" y="{y}" width="{planned * 4}" height="16" rx="2" fill="#dbe9ec"/>')
        lines.append(f'<rect x="144" y="{y}" width="{actual * 4}" height="16" rx="2" fill="#1c706d"/>')
        lines.append(f'<text x="{153 + planned * 4}" y="{y + 14}">{actual} / {planned}</text>')
    lines.append('<text x="144" y="299">Observed visits / planned capacity</text></g></svg>')
    path.write_text("\n".join(lines), encoding="utf-8")


def report_source(directory, revised):
    chart_svg(directory / "capacity.svg", SITES)
    blocks = [
        "---\ntitle: Harbor Access Pilot\nsubtitle: Operating review for the service committee\nauthor: Service Planning Office\n---",
        "# Decision",
        "Retain the extended weekend trial through the next review. Fund a shelter inspection and a route sign audit before extending the pilot to new entrances. The combined decision applies to all ten sites on the monitoring map. Use the site notes to assign owners and the observation register to audit the sample.",
        "![Observed visits and planned capacity for the ten service sites.](capacity.svg)",
        "![Rate equation showing observed visits divided by available slots.](ratio.svg)",
        "Each entry in the register corresponds to an observation window. The site notes describe interventions in place during the window, while the comparison divides the observed visits by the planned capacity. The source represents a synthetic planning exercise. Treat the results as an illustration of the method.[^audit]",
        "[Working documentation on printable data](https://pandoc.org/MANUAL.html) is available for reviewers rebuilding the file.",
        "[^audit]: The sample excludes aborted windows. The register keeps only the observed visits and planned capacity for eligible windows.",
    ]
    if revised:
        blocks.insert(2, "The revised agreement schedules the next committee checkpoint for 14:30 on the third Monday. Review the additional records at the end of the observation register before releasing the second tranche.")
    (directory / "ratio.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="42" viewBox="0 0 500 42">'
        '<text x="3" y="27" fill="#1e3549" font-size="22" font-family="sans-serif">Rate = observed visits ÷ planned capacity</text></svg>',
        encoding="utf-8")
    for index, (site, location, change, observation, planned, actual) in enumerate(SITES, 1):
        content = [
            f"# {site}",
            f"## Operating note",
            f"The duty lead used {location} as the observation point. The trial introduced {change}. During the supervised window, {observation}. The duty lead should include that detail in the next briefing so incoming staff can distinguish a change in routing from a change in demand.",
            f"The site admitted {actual} visitors against a planned capacity of {planned}. The difference is {planned - actual} visits. Reconcile this total to checkpoint R{index:02d} before deciding whether to reuse the change. The gap is a measure of available headroom in the recorded window. A lower total can still conceal a short period of crowding.",
            "| Checkpoint | Planned slots | Observed visits |",
            "|:-----------|--------------:|----------------:|",
            f"| R{index:02d} | {planned} | {actual} |",
            "## Follow-up",
            f"Ask the morning lead at {site} to draw both entry and exit paths on a single map. Compare the map to the next shift's observations before moving any permanent signs. Record who changed the sign position, which walking surface it serves and the time when the new position first took effect.",
            "Count visitors, queues and staffing separately. Store the observation window with its count so the next team can identify overlapping periods. When a note describes an obstruction, preserve the original note and make a separate corrected entry if the route team reaches another conclusion.",
            f"Send the result for {site} to the site owner and discuss it at the next service check-in. If the owner cannot repeat the count at the agreed time, schedule another staffed interval and record the reason before comparing totals.",
        ]
        # Keep the register as one flowing table. Each site note starts on a new sheet.
        body = "\n\n".join(content[:4]) + "\n\n" + "\n".join(content[4:7]) + "\n\n" + "\n\n".join(content[7:])
        blocks.append("::: {.page-start}\n\n" + body + "\n\n:::")
    count = 191 if revised else 180
    rows = []
    for i in range(1, count + 1):
        site, _, _, _, planned, actual = SITES[(i - 1) % len(SITES)]
        rows.append((f"H-{i:03d}", site, str(planned + i % 4), str(actual + i % 5)))
    table = ["| Window | Site | Planned slots | Observed visits |", "|:---|:---|---:|---:|"]
    table.extend("| " + " | ".join(row) + " |" for row in rows)
    blocks.append("::: {.page-start}\n\n# Observation register\n\n"
                  "The table lists the eligible observations. Window IDs are stable across revisions. "
                  "Use them to reconcile additions to the register with the corrected notes.\n\n"
                  + "\n".join(table) + "\n\n:::")
    path = directory / "report.md"
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return path, {"rows": rows, "sites": SITES}


def thesis_source(directory, revised):
    title = "Field Annotation and Audit Trail for Harbor Routes" if revised else "Field Annotation and Audit Trail"
    blocks = [f'---\ntitle: "{title}"\nauthor: Documentation Lab\nlang: en\nabstract: |\n  This synthetic dissertation excerpt tests how field instructions survive pagination, translation review and revision. It uses fictional measurements and a stable vocabulary so supervisors can reconcile cited evidence with the observation record.\n---']
    for index, (heading, italian, french, criterion, exception, decision) in enumerate(CHAPTERS, 1):
        first = [
            f"# {heading}",
            f"## Working definition",
            f"This chapter studies {criterion}. The annotation card gives the observer a named event to record, a way to report uncertainty and a rule for escalation. The procedure can be applied on a busy route without requiring a second screen. It also gives the coordinator enough context to reconstruct the choice after the shift ends.",
            f"An example is {exception}. This event can enter the same log as a routine reading, but it affects the consistency of later comparisons. The first entry therefore holds the observed fact and the later entry holds the judgement. For this chapter, {decision}.",
            f"**Terminology.** The Italian label is “{italian}”. The French label is “{french}”. Use the local label alongside the English heading until the site lead has approved the bilingual card. The word choice should stay consistent when a note is carried across to the next handover.",
            f"Give the training observer one worked example and one borderline example. In the first, the lead checks the event near {criterion} and writes the observation time in the ordinary register. In the second, the observer records {exception} before seeking a judgement. The supervisor reads the note without seeing the intended answer.",
            f"Each note from chapter {index} receives a stable case identifier. Do not copy a later classification into the field note. When staff revise a case, retain both versions with the reason for the second entry. This makes it possible to review the annotation rule separately from the training answer.",
            f"**Field check {index:02d}.** Ask a new observer to explain why {criterion} matters without reading the full card aloud. They should be able to describe one sign that a reading is uncertain and say where that uncertainty belongs in the record. Check their description against the worked example before the next shift.",
        ]
        second = [
            "## Interview evidence",
            f"The field debrief is based on one neutral prompt. Ask the observer to explain {criterion} and to describe what they would do in the case of {exception}. Let them answer in their own language first. Then confirm that the identifier refers to the same event in the register and on the review sheet.",
            f"One version of the short prompt in Italian is “{italian}”. The French version begins “{french}”. The line is a discussion aid. Keep the final written note in the terminology that the training card uses. If a translation changes the event boundary, record that issue and ask the language reviewer to distinguish the two readings.",
            f"**Decision rule.** During adjudication, {decision}. If the speaker thinks the instruction permits an alternative, ask for a concrete example rather than a general preference. Enter that example in the training register under chapter {index}. Keep the decision rule visible so a later reader can trace the original choice.",
            "At the second reading, the coordinator does not see who made the first judgement. They compare the written ground rule, the time of the field observation and the final assigned category. Record disagreements alongside any earlier change in terminology. Preserve the reconciled result and the original note under the same case identifier.",
            f"**Evidence case E{index:02d}.** Document which part of the wording affected the choice. If the difference arose from {exception}, copy only the relevant fragment into the exercise log and retain the full original note in the case file. The next interviewer should be able to recover the decision without guessing the sequence.",
            "The exercise ends once the coordinator has compared both interpretations and recorded the reason for any change. An unresolved note stays in the review register for the following shift. A resolved note remains linked to its first reading, its revision date and the precise wording the team agreed to use.",
        ]
        if revised and index == 4:
            second[2] = second[2].replace("The line is a discussion aid.", "Check the quarter-hour after a transfer.")
        blocks.append(":::: {.chapter-group}\n\n" + "\n\n".join(first) + "\n\n"
                      + "::: {.page-start}\n\n" + "\n\n".join(second) + "\n\n:::\n\n::::")
    path = directory / "thesis.md"
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return path, {"chapters": CHAPTERS, "title": title}


def plot_preprint(path, measurements):
    import pymupdf as pdf

    with pdf.open() as document:
        page = document.new_page(width=480, height=218)
        font = Path(__file__).resolve().parents[1] / "assets/fonts/SourceSerif4-Regular.otf"
        page.insert_font(fontname="chartlabels", fontfile=font)
        page.draw_line((50, 180), (454, 180), color=(.21, .29, .33))
        page.draw_line((50, 180), (50, 28), color=(.21, .29, .33))
        for tick in range(0, 7, 2):
            y = 180 - tick * 20
            page.draw_line((50, y), (450, y), color=(.83, .87, .88), width=.55)
            page.insert_text((26, y + 3), str(tick), fontname="chartlabels", fontsize=9)
        for column, color in ((1, (.40, .49, .53)), (2, (.03, .41, .42))):
            points = [pdf.Point(66 + i * 22, 180 - row[column] * 20) for i, row in enumerate(measurements)]
            page.draw_polyline(points, color=color, width=1.6)
            for point in points:
                page.draw_circle(point, 2.0, color=color, fill=color)
        for i in range(0, len(measurements), 3):
            page.insert_text((62 + i * 22, 197), str(measurements[i][0]), fontname="chartlabels", fontsize=9)
        page.insert_text((66, 14), "Reference error and held-out error by block", fontname="chartlabels", fontsize=12)
        page.insert_text((210, 214), "Calibration block", fontname="chartlabels", fontsize=10)
        document.save(path)


def preprint_source(directory, revised, template):
    title = "A Paired Bench Study of Portable Sensor Calibration"
    count = 18 if revised else 16
    data = [(i, (22 + (i * 13) % 34) / 10, (5 + (i * 7) % 16) / 10) for i in range(1, count + 1)]
    plot_preprint(directory / "plot-native.pdf", data)
    subprocess.run([os.environ.get("OMNIPDF_QPDF") or "qpdf", "--force-version=1.5", "--object-streams=disable",
                    directory / "plot-native.pdf", directory / "plot.pdf"], check=True, timeout=30)
    rows = "\n".join(f"{i:02d} & {raw:.1f} & {filtered:.1f} " + r"\\" for i, raw, filtered in data)
    unadjusted = sum(row[1] for row in data) / count
    adjusted = sum(row[2] for row in data) / count
    front = template.split(r"\begin{document}", 1)[0].replace("@@TITLE@@", title).replace("@@DATE@@", "")
    front = "\n".join(line for line in front.splitlines() if "@@" not in line)
    body = r"""
\begin{document}
\maketitle
\begin{abstract}
A portable sensor must remain interpretable when its reading is transferred between two controlled rooms. This fully synthetic bench study compares unadjusted and paired readings on NUMBER held-out blocks. The adjustment reduces the mean absolute deviation from RAWERROR to ADJERROR dB in the supplied data. The result characterizes the comparison method under an explicit signal model and supplies no field-performance estimate.
\end{abstract}

\section{Introduction}
The question is whether a second reference observation can improve interpretation after a sensor is moved between two rooms. A fixed calibration subtracts the same offset from every reading. A paired calibration estimates each reading from a short reference window that brackets the transfer. The resulting difference matters if a reviewer must decide how much of an observed change belongs to the reference rather than the measured signal.

The work makes three practical contributions. It states the rule for holding out blocks before the error calculation, reports each paired observation to one decimal place and explains how an independent reader can reproduce the aggregate. The synthetic bench protocol defines the timing convention and the start and end of a block \cite{protocol}. A separate note lists the release columns and their units \cite{ledger}.

The intended comparison is numerical. No participant was recruited and no measurement from a real worksite is used. Each block contains a portable-sensor reading and a matching reference. Keep the two channels together when transcribing the table. The calculation requires both values from the same observation window and cannot be reproduced by pooling unmatched records.

The distinction also matters when interpreting a field deployment. A sensor relocated during a shift may encounter a different distribution of signals. Under those circumstances, a change in measured error may reflect the new environment or an instrument mismatch. The controlled exercise separates those questions so an independent reader can examine the adjustment rule directly.

\subsection{Acceptance criteria}
The primary criterion is a decrease in the mean absolute deviation over the predeclared comparison set. Report the two means in the same units and keep both values visible in the abstract. A mean that improves while an isolated block gets worse would still be a useful result, but the worsening block would require a separate note instead of being hidden by the aggregate.

The secondary criterion is consistency between the publication artifacts. An independent reader must recover each row from the exported table, match the associated values to their block and trace the equation used to calculate the result. The graph provides a compact view of the same ledger. A mismatch between its values and the printed table is an editorial error even when the arithmetic in the prose is correct.

\clearpage
\section{Signal model}
Write the recorded value as the sum of an observation, an offset and a residual that may vary over the reference interval. The study treats the two reference observations as known data. For block $i$, let $x_i$ be the observed value and $r_i$ the reference. The absolute departure is compared on the same measurement scale in both conditions.

\begin{equation}
  e_i=|x_i-r_i|,\qquad E=\frac{1}{n}\sum_{i=1}^{n}e_i .
  \label{eq:error}
\end{equation}

The index $i$ labels a held-out block and $n$ counts the blocks that satisfy the eligibility rule. Equation~\eqref{eq:error} averages absolute deviations. Calculating the absolute value after taking an average would answer a different question because positive and negative departures can cancel. The release ledger specifies the rounding stages used in the example.

For the comparison, both columns use the same event window. The adjustment is estimated separately from the reported evaluation observations. This separation prevents an observer from choosing a better-looking offset after reading the held-out results. Fix the model before calculating any change in the mean.

\subsection{Offset interpolation}
If $t$ falls between two reference times $t_0$ and $t_1$, define the interpolation weight by the relative elapsed interval. The two endpoints retain their original order. Swapping the endpoints and their offsets together produces the same result. Swapping only the offsets changes the estimate and is a useful implementation control.

\begin{equation}
  w(t)=\frac{t-t_0}{t_1-t_0},\qquad
  b(t)=(1-w(t))b_0+w(t)b_1 .
  \label{eq:offset}
\end{equation}

Treat an event outside the window as a separate observation. Extrapolation creates a modelling choice that is outside the paired comparison. The appendix explains how reviewers can identify excluded records.

\section{Synthetic bench method}
The synthetic instrument moves from one room to a second room at the midpoint of every observation window. Both rooms use the same reference signal. The rule compares deviations in decibels after the signals have been assigned to their paired blocks. A block enters the evaluation only when its two reference timestamps bracket the sensor observation.

The reference check is taken at the beginning and the end of each twelve-minute block. The test data supply held-out errors after both rules have been applied. No parameter fitting occurs in the steps used to reproduce the reported aggregate. A reviewer can therefore check the publication using only the two columns in Table~\ref{tab:heldout}.

\subsection{Eligibility and timestamp reconciliation}
Start the ledger with one record per scheduled window. Add the paired timestamps before copying any result. If the sequence contains an observation taken before its window or after the second reference reading, resolve the timestamp against the original note. Keep the original value alongside any corrected timestamp. A later reviewer should be able to separate corrections to the record from changes to the inclusion rule.

The reported table contains eligible blocks only. An absent observation remains absent in both columns and does not receive a zero. The underlying counts should be reconciled before calculating means, because an accidental zero in one column can imitate an improvement. The same check applies when an operator enters an observation under a different block ID. Recover the intended ID from the source note before comparing the two readings.

\begin{center}
  \includegraphics[width=.89\linewidth]{plot.pdf}
  \captionof{figure}{Unadjusted (gray) and adjusted (teal) held-out deviations. The vertical scale is in dB.}
  \label{fig:trajectory}
\end{center}

Figure~\ref{fig:trajectory} plots the two sequences in the original block order. The curves are joined only to aid comparison within a fixed sequence of blocks. A connecting segment is not an estimate of an unobserved signal. A reviewer looking for the difference between adjacent blocks should compare the table values associated with those block IDs.

The blocks are illustrative and carry equal weight. No uncertainty interval is presented because the synthetic sequence is fixed here. An analysis for a field decision would require a sampling frame and a plan for interruptions and outliers, specified before collection.

\section{Held-out results}
The adjusted deviation is below the unadjusted deviation in every supplied block. The mean reported in the abstract uses Equation~\eqref{eq:error} with $n=NUMBER$. Table~\ref{tab:heldout} preserves individual block identities, allowing readers to verify the calculation with a worksheet or a short script.

\begin{table}[htbp]
\centering
\caption{Held-out paired absolute deviations.}
\label{tab:heldout}
\begin{tabular}{@{}lrr@{}}
\toprule
Block & Unadjusted (dB) & Adjusted (dB) \\
\midrule
DATAROWS
\bottomrule
\end{tabular}
\end{table}

The input regime supplies the same number of observations to the two columns. Every row reports one paired check on one block. The unadjusted column is the baseline; it uses the original sensor offset. The adjusted column uses Equation~\eqref{eq:offset}. A row with an unpaired number would invalidate that comparison and should be excluded with a reason.

Calculate both means before rounding. Check the printed block identifiers and units before entering the numbers into a worksheet. A transcription that preserves the totals but reorders one column can give a correct mean and an incorrect paired interpretation, so compare record addresses as well as marginal totals.

\subsection{Reconciliation of table and figure}
Keep the baseline and adjustment in separate numeric columns and use the held-out block identifier as the join key. Export the plotting input from that ordered ledger. The first point on each curve must refer to the first held-out block rather than the first record in an unrelated time series. For inspection, sample a low and a high deviation on each curve and check their labels against the corresponding table rows.

A reviewer can compare the figure and the table without resolving an exact point from its graphic height. The units are identical and the order is encoded by the block labels. Read the underlying value from the table. Use the figure to see the sequence and the pairwise relationship, since a line suggests continuity differently from a register of discrete blocks.

\section{Sensitivity analysis}
A block is the smallest unit of this comparison. Removing a block removes one observation from each column. It is not appropriate to remove a single large error from only one column and keep the matching observation in the other. The following leave-one-out calculation shows how an observer could examine dependence on the largest retained departure.

\begin{equation}
  E_{(-j)} = \frac{nE-e_j}{n-1}, \qquad n > 1 .
  \label{eq:loo}
\end{equation}

Evaluate Equation~\eqref{eq:loo} for the same index $j$ in both conditions. This directly compares the recalculated summaries on the same blocks. A separate analysis may examine removing the block with the largest paired change, although that question should remain distinct from an inspection of the largest individual error.

The interpolation rule also depends on the allowed interval between reference samples. Shortening that interval changes which observations remain eligible. The reference checks were designed to be fixed in this exercise. In an operational assessment, record the accepted timing rule before deciding whether a block can contribute to the summary. Use the same rule for all candidate adjustments.

A second form of sensitivity concerns the reference instrument. Any error shared between the two sample observations carries through to both comparisons. It is therefore useful to record where the reference instrument was positioned and when its own setting was last verified. The bench example keeps its reference constant to isolate the proposed comparison.

Do not infer a maximum possible error by inspecting the largest row in the table. A maximum outside the tested conditions requires a separate set of assumptions and a separate experiment. In particular, temperature excursions beyond the reference windows may change the observed signal and the offset at the same time. This example does not model that interaction.

\subsection{Sensitivity to rounding}
The ledger stores one decimal place so the independent calculation can reproduce the result exactly. Rounding each row to an integer before summing would discard variation linked to the recorded timing. It would also create a different calculation for readers working from the table than for the original reviewers working from the ledger. The printed means use two decimal places only after the sum and division are complete.

The synthetic values do not quantify uncertainty in the reference device. A cautious presentation keeps the displayed decimal places separate from any claim about field accuracy. For an instrument study, state the measurement resolution and the basis for using each decimal place. The example uses its recorded precision for checking arithmetic, not for estimating physical confidence.

\section{Scope and limitations}
This work uses fictional values generated for a repeatable PDF and numerical verification exercise. It demonstrates a complete method for carrying exact inputs, an equation, a figure and a numeric result through the same review. It does not evaluate electronic noise, long-term drift, independent observer agreement or a particular instrument model.

A hardware assessment would specify acceptable error before testing and would justify the selection of instruments. It would also keep a separate record of calibration verification and measurement conditions. The present report points to these requirements only to distinguish them from the synthetic arithmetic, not to suggest that the requirements were met.

\subsection{Reproducing the calculation}
Transcribe the row IDs and both deviations from Table~\ref{tab:heldout}. Count NUMBER block IDs. Calculate the two column sums independently, then divide both by the common count. Rounded to two decimal places, the means are RAWERROR dB and ADJERROR dB. Check the order of the columns by comparing the labels in the table and Figure~\ref{fig:trajectory}.

If a spreadsheet imports the values using a locale-specific decimal separator, first inspect the imported cell types. A cell stored as text may be ignored by an average formula. Compare the number of numeric cells to the row count before trusting the computed mean. The source ledger documents the decimal separator and units expected by this exercise.

\subsection{How to use the result}
A reader can use this example as a reproducibility checklist. Examine the block eligibility rule, confirm the record addresses, compare the figure to the table and recompute the summary. A reviewer should then read the limitations to see which conditions are absent from this small record. The example is suitable for testing a publication workflow because the reported claims can be checked directly.

\subsection{Transfer to a field protocol}
A field study would begin with an instrument inventory and a written rule for matching signals across rooms. Identify which instrument supplies the reference, which is treated as the portable sensor and who records the times. Publish a calibration plan before inspecting any readings. A reviewer should be able to tell from the plan which comparisons are confirmatory and which are exploratory.

The schedule should include an explicit policy for missing observations. Some blocks may be unavailable because the instrument was relocated too early or because an event prevented the second reference check. Keep an account of both conditions. Retaining those counts lets an independent reviewer assess whether the usable blocks represent the intended operating conditions or only the easy cases.

Choose a comparison rule that can be applied identically at each site. If the time between observations differs across rooms, record that interval and decide whether to compare it separately. The direction of a change in mean error can depend on which intervals enter the summary. A field report should state the operating range over which its estimate applies and describe exceptions in the original measurement units.

Before delivery, reconcile the instrument inventory, the raw observations and the plot. A reviewer should be able to start with a single plotted point, find the corresponding observation, and locate the timing rule used to include it. Preserve an archived copy of the exact source used in the report. When additional records arrive, update the arithmetic and the captions together so the edited report remains internally consistent.

\clearpage
\appendix
\section{Record integrity checklist}
The table has one row per held-out block. Enter each block identifier as a stable label and keep the one-decimal-place deviations in numeric form. Compare the number of rows against the abstract before using the values in any plot. The appendix treats replacement of a row and addition of a new block as distinct revisions.

The printed table reports measurement-scale deviations and their labeled pairing. If an updated release provides new observations, keep the old block identifiers and append the new ones. The revision metadata can then tell a reader whether a change in an aggregate is due to a revised value or a newly included observation.

An unsuccessful cross-reference or a missing figure changes the usefulness of the paper even when the arithmetic is correct. Verify the printed reference to Equation~\eqref{eq:loo}, inspect the complete trajectory, and confirm that Table~\ref{tab:heldout} and the bibliography are readable on screen at their output size.

\subsection{Review sequence}
First, match the mathematical definition to the units in the table. Next, check the endpoints of the reference interval and copy one representative block into the review worksheet. Recompute that row before checking the full release. This small reconciliation makes an incorrect choice of units more visible than converting the entire record at once.

Once every row and label is matched, recompute the two means and compare the results with the abstract. Record the input version and the difference, if any, in the release log. Use the same input version when checking the figure. The reference to the original protocol lets a reader identify what would have to change if the bench timing were revised. Carry that version reference into the review record for the next draft.

REVISION

\paragraph*{Disclosure.}
The manuscript and data are synthetic fixtures. A deterministic generator produces the values, while OmniPDF and Tectonic generate and check the publication candidate. No field or human-subject research is reported.

\begin{thebibliography}{9}
\bibitem{protocol} Synthetic bench protocol. Timing and calibration convention for the portable sensor exercise. Version 1.
\bibitem{ledger} Synthetic release ledger. Dictionary of fields and units for the held-out calibration blocks. Version 1.
\end{thebibliography}
\end{document}
"""
    replacements = {"NUMBER": str(count), "RAWERROR": f"{unadjusted:.2f}", "ADJERROR": f"{adjusted:.2f}",
                    "DATAROWS": rows, "REVISION": ("This revision adds blocks 17 and 18 and recomputes both column means."
                                                   if revised else "This edition records the first sixteen eligible blocks.")}
    for marker, value in replacements.items():
        body = body.replace(marker, value)
    path = directory / "preprint.tex"
    path.write_text(front + "\n" + body, encoding="utf-8")
    return path, {"rows": data, "means": (unadjusted, adjusted), "title": title}
