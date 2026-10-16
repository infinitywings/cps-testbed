# Local RKA project

The current research knowledge base is **CPS Benchmark**, created locally on 2026-10-16 at the PI's explicit request. This is a new project, not a copy of the inaccessible remote database.

| Setting | Value |
|---|---|
| Project ID | `prj_01M5315F5HGSWTYBAS18P17E7C` |
| Dashboard and REST | `http://127.0.0.1:9712` |
| Codex integration | Local STDIO MCP, `rka@rka` plugin |
| RKA data directory | `C:\Users\missi\.rka` |
| RKA source checkout | `C:\Users\missi\Code\rka-core` |
| RKA runtime | `C:\Users\missi\Code\rka-runtime` |
| Startup | Current-user sign-in task `RKA Core Local` |
| Research snapshot commit | `a00a08b2aafd3ccabecf224eb6b7c5ab8727084c` |

Every scoped MCP call must explicitly include this project ID. Selecting a project in the dashboard does not set an MCP default. Do not use the former remote project ID for this workspace's new research records.

```python
rka_query(args={
    "operation": "status",
    "project_id": "prj_01M5315F5HGSWTYBAS18P17E7C",
})
```

## Imported knowledge

The verified bootstrap contains:

- **83 registered sources:** 70 local files, including four original publication PDFs, and 13 repository locators with the recorded artifact audits. File bytes were checked against SHA-256; repository tree hashes remain explicitly distinguished from commit IDs.
- **101 literature and reference records:** all 98 original bibliography slots are accounted for, with duplicate references merged and composite references split. These include the 22 original-section audits and four follow-up works. Reading status is attributed to the earlier source notes: 46 records report relevant full-text reading and 55 remain to read; this ingestion did not newly read or reproduce those papers.
- **111 journal entries:** source snapshots, exact PI instructions, current implementation and result caveats, historical choices, proposed designs, and ten concise retrieval summaries.
- **4 active PI decisions:** the new local destination, independently configurable information/action permissions, original-text evidence for novelty judgments, and the benchmark's applicability/usability/fairness and reuse goals.

RKA also generated 12 journal entries from the completion report's findings, anomalies, questions and codebase state. These are tagged `mission-closeout`; the final project total is **123 journal entries**, including the 111 imported and curated entries above.

The proposed main question, three RQs, confirmation scheduler, pilot sizes and future milestones remain proposals. Repository-recorded historical choices are attributed as such. No scientific claims were automatically promoted, and claim-extraction maintenance suggestions are not evidence of failed ingestion.

The current design is in [RESEARCH_DESIGN.md](RESEARCH_DESIGN.md); evaluation requirements and implementation status are in [EVAL_PROTOCOL.md](EVAL_PROTOCOL.md) and [PROGRESS.md](PROGRESS.md). Historical source snapshots do not override their later corrections.

## Retrieval and limitations

Use short queries with an explicit entity type, then fetch the full result. Verified retrieval examples include `SIMPLE` and `5376` for journal entries, `ThreatSpec` for the permission contract, and `Multi-Fidelity` for literature. Follow a source's stored `src_` / `art_` references for the archived original.

The native FastEmbed backend currently rejects embedding inputs above **2,048 UTF-8 bytes**. Some long journal and source-metadata records therefore lack vectors. Their full content remains stored and available to keyword retrieval; no text was truncated to conceal this limitation. Ten bounded summaries of the main requirements, findings and proposals have individually verified vector metadata. Do not describe this as complete semantic indexing of the whole corpus.

The prior evaluation issues remain open: unequal aggregate GA/Random search budgets, non-monotone alarm-event calibration, the local SIMPLE-like implementation, and backend semantic qualification. Ingestion did not repair benchmark code or run new experiments. Exact replay is not physical truth; current evidence does not establish detector-rank reversal or novelty of the proposed method.

## Provenance and recovery

- PI authorization: `jrn_01M531AD3HHV4YF7VS5PTN2GZD`.
- Project destination decision: `dec_01M531B88DDCREWHQ4ZAP3VG5J`.
- Ingestion mission: `mis_01M531CDS407Q208RHQBHCQKFS`.
- Reviewed manifest and scripts: `outputs/rka_ingest_20261016/`.
- Durable write receipts: `C:\Users\missi\.rka\ingestion\cps-20261016\receipts.json`; mirrored in the output directory.
- Verification: `outputs/rka_ingest_20261016/verification.json` and `retrieval_verification.json`.
- Portable export: `outputs/rka_ingest_20261016/cps-benchmark.rka-pack.zip`.

The source manifest is a frozen pre-bootstrap research snapshot. These project-binding documents are subsequent operational bookkeeping; changing them does not retrospectively change the imported source hashes. Import operations are scoped and resumable from receipts; never repeat uncertain non-idempotent writes without reconciliation.
