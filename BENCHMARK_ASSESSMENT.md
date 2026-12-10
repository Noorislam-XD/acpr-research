# Benchmark assessment

**Finding:** I have not found a vetted, public benchmark that supplies all four ACPR inputs (query relevance, link graph, semantic/content signal, temporal signal, and an operational source-trust signal) with compatible document IDs and clear reuse terms.

| Candidate | Useful fields | Gaps / constraints | Decision |
| --- | --- | --- | --- |
| Microsoft MSLR-WEB10K | 10k query groups, query-url features, graded relevance; includes PageRank and page quality classifier features. | No raw query text or explicit timestamp/freshness feature; Microsoft requires reading and accepting its agreement before use. | Possible licensed component study, not full ACPR. Do not access until the researcher accepts the terms. |
| TREC-COVID / CORD-19 | 50 topics, graded judgments, query descriptions, article publication dates, and five time-stamped corpus releases; parsed article text may support semantic scoring and references. | CORD-19 terms grant use/derivatives for text and data mining only, and individual paper licenses vary. Citation links would need extraction and document-ID matching; no defensible trust feature identified. TREC-COVID's complete collection is a retrospective final snapshot, so temporal experiments must use the chronological qrels and matching round snapshots correctly. | Promising three-signal study candidate if the researcher accepts CORD-19 terms and a defensible, license-aware subset can be constructed. No download/use until terms are accepted. |
| LongEval 2025 Web Retrieval | Query and document snapshots over time, click-model relevance labels; 18M training query-document associations. | The repository lists 124.2 GiB of data and a Qwant Attribution-NonCommercial-ShareAlike license; no aligned hyperlink graph or explicit trust signal was identified. | Poor fit for a lightweight, public code-and-paper release. |
| LongEval 2026 Sci Retrieval | Official task materials list 100 training queries and 381 test queries, qrels, three evolving corpus snapshots, publication metadata, and citation triplets with timestamps mapped to CORE document IDs. This may support a partial link/semantic/temporal study. | As checked 2026-12-11, the TU Wien record still presents itself as an unpublished preview and the Rights/License field is blank, despite a metadata modification date of 2026-10-30. No source-trust field is identified. The repository lists 30.9 GiB of files, though query/qrel files and abstract-only collections are smaller. LongEval participants already tested citation and recency boosts over BM25, so those additions alone are not novel. | Do not download/use until the record is published and reuse terms are explicit. If terms permit, conduct a clearly labeled three-signal study and compare query-conditioned gating against static boosts and the task baselines. |

## Sources

- [Microsoft MSLR dataset page](https://www.microsoft.com/en-us/research/project/mslr/) documents its 136 features, PageRank and quality features, and required agreement.
- [NIST TREC-COVID data page](https://ir.nist.gov/trec-covid/data.html) documents the final 50-topic collection, graded qrels, and chronological snapshot/qrel cautions.
- [CORD-19 dataset license](https://github.com/allenai/cord19/blob/master/LICENSE) limits use and derivatives to text and data mining; [CORD-19 schema](https://github.com/allenai/cord19) documents publication dates, per-document license metadata, and parsed-text availability.
- [LongEval 2025 official dataset record](https://researchdata.tuwien.at/records/th5h0-g5f51) documents its collection, size, and Qwant license.
- [LongEval 2026 task description](https://clef-longeval.github.io/tasks/) documents BM25 and Qwen3-Embedding-4B baselines, train/test queries, evolving snapshots, qrels, and timestamped citation mappings.
- [LongEval 2026 TU Wien record](https://researchdata.tuwien.at/records/6avmz-esd52) currently marks itself as a preview of an unpublished record; its Rights/License section is blank. It reports 100 training queries, 381 test queries, and 30.9 GiB across all listed files.
- [CIR at LongEval 2026](https://ceur-ws.org/Vol-4283/paper376.pdf) reports a BM25 reranker with publication-recency and citation boosts.

## Implication for ACPR

The first paper should not claim a full four-signal benchmark until `trust` has a measurable, defensible source and the dataset terms permit the intended analysis and release. A three-signal experiment on LongEval Sci could test contextual weighting of citation/PageRank, semantic relevance, and freshness, while explicitly calling it a partial ACPR evaluation. It would not establish the original four-signal model or algorithmic novelty.
