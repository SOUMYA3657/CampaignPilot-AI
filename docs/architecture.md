# Agent integration guide

[Back to the README](../README.md)

## 1. System overview

![System architecture](diagrams/architecture.svg)

One Python controller coordinates two local models and read-only evidence tools. The diagram shows logical dependencies. Media preprocessing runs before live planning. Inference uses local HTTP requests, and uploaded predictions require a separate manual action.

## 2. Evidence retrieval

![Evidence joins](diagrams/evidence.svg)

The campaign ID selects the shared brief and ad catalog. The case ID selects scopes. Delivery IDs connect ads and scopes to performance snapshots, test assignments and segment reports. A record can be published before it settles. Pending counts must not be treated as zero.

## 3. Vision and recovery

![Vision pipeline](diagrams/vision.svg)

OpenCV samples stills and videos. The preview cache uses image bytes, model name and prompt. Different ads can reuse the same media. Recovery tries a shorter question on unresolved previews and stores the merged results separately. Captions are candidate observations. Original audio and unsampled frames can contain information the agent misses.

## 4. Budget logic

![Decision flow](diagrams/decision.svg)

| Quantity | Calculation |
|---|---|
| Cost per qualifying outcome | Historical spend divided by confirmed qualifying outcomes, when positive |
| Net contribution | Qualifying units times applicable unit margin minus spend |
| Secondary rate | 100 times numerator divided by denominator, when available |
| Clicks per 100 starts | 100 times CTA clicks divided by playbacks at segment start |
| Remaining funds | Campaign budget minus rollout allocations |
| Priced test | Twice the per-arm media budget plus applicable one-time fees |

For a fixed reservation the forecast can round down projected units. Rate limits are evaluated before presentation rounding. Missing or unresolved evidence may prevent a booking. A proposed experiment is budgeted separately from rollout.

## 5. Evaluation and resumption

![Evaluation pipeline](diagrams/evaluation.svg)

Each case produces a base trace. Refinement runs before evaluation even when the base trace is cached. A hard validation failure stops export. Review flags stay visible in the report. Before relying on a result, follow its source IDs back to the supplied records and inspect the applicable creative.

## Source map

| Module in code/ | Responsibility |
|---|---|
| evidence.py | CSV inputs, Markdown briefs, SQLite and local media access |
| metrics.py and finance.py | Snapshot status, signed terms, rates and forecasts |
| controller.py | Structured Qwen routing and evidence selection |
| media_scan.py, vision.py and recover_vision.py | Previews, captions, retries and galleries |
| comparisons.py | Arm-level observations and segment engagement |
| optimizer.py | Spending order, limits and available capacity |
| campaign.py | Request constraints, evidence citations and draft experiments |
| refine.py | Placement matching, conditional experiments and pricing |
| main.py | Checkpoints, evaluation, CSV validation and packaging |

Each diagram has an editable Graphviz DOT source, an SVG for GitHub and a PNG for presentations. For example, from the project root with Graphviz installed, regenerate the overview with `dot -Tsvg docs/diagrams/architecture.dot -o docs/diagrams/architecture.svg`.
