---
title: Campaign allocation review
subtitle: Acquisition pilot · Synthetic example
---

# Channel efficiency

Retain the email allocation and reserve a smaller expansion for search. The pilot compared qualified enquiries across three channels under one attribution rule. Keep the observation window fixed during the next review.

| Channel | Spend (EUR) | Qualified enquiries |
|---|---:|---:|
| Search | 760 | 38 |
| Email | 420 | 28 |
| Social | 620 | 20 |

![Qualified enquiries by channel during the pilot.](charts/channels.chart.json)

The eligible enquiry is the reporting unit. Spending efficiency should guide test design alongside the amount of demand each channel can handle. [Pandoc’s Markdown reference](https://pandoc.org/MANUAL.html) describes the editable source format.

::: {.page-start}

# Weekly trend

Keep the launch and follow-up weeks separate when reading the series. The dashboard uses the same qualification rule across the observation window, so the plotted points can be compared on the same basis.

![Weekly qualified enquiries under a consistent rule.](charts/trend.chart.json)

The fourth week ended at 26 qualified enquiries. Treat the observed increase as a reason to run the next test under the same conditions.

:::

::: {.page-start}

# Allocation bridge

Use the bridge to distinguish the opening allocation, incremental changes, and the reconciled total. The arithmetic is reproducible from the provided CSV.

![Changes to the next campaign allocation in EUR.](charts/bridge.chart.json)

The EUR 2,150 total follows from EUR 1,800 carried forward, a EUR 500 search test, and a EUR 150 reduction in social spending.

:::
