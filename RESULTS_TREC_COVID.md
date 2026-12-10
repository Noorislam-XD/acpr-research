# TREC-COVID ACPR pilot results

**Status:** exploratory partial three-signal reranking evaluation. These results do not establish algorithmic novelty, full four-signal ACPR, or superiority over Google Search.

## Evaluation summary

The evaluation used the TREC-COVID Round 5 topics and matching qrels with the CORD-19 2020-07-16 snapshot. Article records were restricted to metadata licenses `CC0` and `CC-BY`. The output contains aggregate metrics only; the corpus, article text, per-query predictions, and document identifiers remain local.

The primary setting used 180-day freshness and five-fold query-disjoint cross-validation with seeds 7, 13, 31, and 43. Each of the 50 queries was held out once per seed. Scores below average each query's four held-out NDCG@10 values, then average over queries. Confidence intervals use 4,000 paired query-bootstrap resamples. Training used 350 epochs, learning rate 1.0 with the implementation's decay schedule, L2=0.02, and 1,024 sampled preference pairs per epoch.

| Method | Mean NDCG@10 |
| --- | ---: |
| Equal-weight fusion | 0.471806 |
| Learned static fusion | 0.462644 |
| BM25 only | 0.452091 |
| Adaptive ACPR (partial three-signal) | 0.433862 |
| Query-induced HITS authority | 0.334930 |
| PageRank | 0.196468 |

Paired adaptive-minus-baseline deltas (95% query-bootstrap CI):

| Baseline | Delta | 95% CI |
| --- | ---: | ---: |
| Equal-weight fusion | -0.037944 | [-0.077027, -0.001919] |
| Learned static fusion | -0.028782 | [-0.063434, +0.003749] |
| BM25 only | -0.018229 | [-0.082037, +0.047118] |
| Query-induced HITS | +0.098932 | [+0.016191, +0.173996] |
| PageRank | +0.237393 | [+0.161960, +0.314904] |

The pilot does not support the hypothesis that adaptive contextual weighting improves over fixed equal-weight fusion. Its difference from BM25 is uncertain. It exceeds the graph-only baselines on this candidate pool, but the citation graph is sparse and incomplete, so this is not a strong graph-method conclusion.

## Sensitivity and ablations

Single-seed (seed 7) freshness sensitivity, reported as ACPR / equal fusion / learned static fusion / BM25:

| Freshness half-life | ACPR | Equal | Learned static | BM25 | ACPR minus equal, 95% CI |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30 days | 0.42577 | 0.43435 | 0.43171 | 0.45209 | [-0.0222, +0.0042] |
| 90 days | 0.42028 | 0.45929 | 0.45723 | 0.45209 | [-0.0749, -0.0045] |
| 180 days | 0.43526 | 0.47188 | 0.46233 | 0.45209 | [-0.0754, -0.0002] |
| 365 days | 0.45280 | 0.48435 | 0.47211 | 0.45209 | [-0.0632, -0.0021] |

At the 180-day seed-7 setting, full ACPR scored 0.43526. Removing link changed the score by +0.001412 (full minus ablated; 95% CI [-0.000239, +0.004476]); removing BM25 text match changed it by +0.030762 ([-0.003340, +0.064252]); removing freshness changed it by -0.017823 ([-0.084633, +0.044290]). Trust was unavailable and fixed at zero, so its ablation is degenerate and says nothing about trust.

## Data coverage and limitations

- The filtered set contains 50 topics, 9,359 judged query-document rows, and 4,914 unique candidate papers. Two `-1` unjudged rows were excluded. All 50 topics retain relevant judgments.
- The conservative article-license filter retained about 13.5% of the original 69,316 usable qrel rows; 86.5% were excluded. Results therefore describe a restricted pool and may not generalize to the complete collection.
- BM25 uses title and abstract, query text only, with `k1=1.2`, `b=0.75`; documents without abstracts use title only. It is lexical text matching, not an embedding-based semantic model.
- The citation extraction pass produced 25,216 edges over 16,603 eligible papers and matched only about 3% of bibliography entries to eligible CORD-19 records. The sparse graph limits interpretation of link features and graph baselines.
- Freshness uses publication dates relative to the Round 5 snapshot. Ninety-one retained query-document rows lack a publication date and receive freshness zero.
- Query-context features are fixed lexical and specificity heuristics, not validated measures of user intent. The source-quality/trust feature is absent.
- TREC-COVID qrels are pooled judgments. This is reranking of judged candidates, not exhaustive web retrieval. The collection has only 50 topics.
- The confidence intervals describe query resampling for this benchmark and do not account for collection construction, license filtering, model-selection, or cross-dataset uncertainty.
- Per-fold metrics and preprocessing/training wall-clock costs were not preserved in the aggregate report. They should be recorded in a rerun before any formal submission.

## Reproducibility fingerprints

Historical primary results were produced by `acpr.py` at source commit `c5f9824`, SHA-256 `7b97d16bdc783ea26c15b9f6e57162a184ce764f21fc35364e7f4b6ae717677a`. The current default settings preserve those optimizer defaults; later code exposes them as command-line options. The full run was not repeated on the newer source snapshot.

The local preprocessing manifest records:

- Metadata SHA-256: `bd93215b369d586169b119a7f51a6cf4c61485c68fa8a88ae99abe181393c16b`
- Topics SHA-256: `4fc339ae8333a545ca50826357adf5eec8434df557bbce2dc40e8efd01380f42`
- Qrels SHA-256: `84a374f40a893250a37948c8d60d5e32916e1d60a53bc44d09e32043b4d37e9e`
- CORD-19 citation archive SHA-256: `35d1454a71de72b7a0e4302869457352fb6fd657daa589c2d86e727d5a419c8d`
- Preprocessor SHA-256: `1c06162f3c5c13e8395bc31a7d372424118cf6c7d1459bce1557f50c40935f29`
- Filtered candidate CSV SHA-256: `30323530418efb2c6d2e171e06c3a11a077712920d2b83912b6d805c1045e0e7`
- Citation edge CSV SHA-256: `aee10e9a5840d9eadbee382cdcdfbd13d8c8251956319c0660e76289c35f131dd`

Input files and per-run JSON results are not included in this repository. Reproduction requires access to the matching TREC-COVID and CORD-19 snapshots and compliance with their terms. See [TREC_COVID_PROTOCOL.md](TREC_COVID_PROTOCOL.md), [CORD-19 license](https://github.com/allenai/cord19/blob/master/LICENSE), [NIST TREC-COVID data](https://ir.nist.gov/trec-covid/data.html), [TREC-COVID collection paper](https://doi.org/10.1145/3451964.3451965), and [CORD-19 paper](https://aclanthology.org/2020.nlpcovid19-acl.1/).
