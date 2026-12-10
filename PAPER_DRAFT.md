# An Empirical Study of Adaptive Contextual Fusion for Web Ranking

**Status:** working draft; no real-data results; the proposed high-level combination overlaps prior work and is not claimed as novel.

**Authors:** To be confirmed by the actual contributors. Do not submit with invented names, affiliations, or claims.

## Abstract

Web ranking systems combine multiple signals, and prior work has studied query-dependent learning-to-rank features, topic-sensitive PageRank, and adaptive freshness/relevance trade-offs. This work-in-progress evaluates whether one transparent softmax mixture over link importance, semantic relevance, freshness, and a declared source-quality signal improves held-out ranking quality over PageRank and fixed-weight fusion. The mixture weights are conditioned on a query-context vector and fit with pairwise logistic loss over relevance judgments. The current implementation is a reproducible Python scaffold only. It has not yet been evaluated on a public benchmark with aligned graph, content, temporal, source-quality, and relevance data; therefore it makes no effectiveness claim and does not claim the high-level idea is novel. The planned evaluation uses query-disjoint splits, NDCG@10, ablations, paired uncertainty estimates, and computational-cost reporting.

## 1. Research question

Does a learned query-contextual combination of four precomputed signals improve ranking quality on unseen queries compared with PageRank alone and a fixed mixture, when all methods share the same candidate set and data split?

The hypothesis is empirical and may be rejected. A contribution claim will only be made if a literature review identifies a specific gap and experiments establish a reproducible improvement.

## 2. Method

For query `q` and candidate page `p`, let `x(p,q) = [L, R, F, T]` be link, semantic, freshness, and trust/source-quality scores. Let `z(q)` encode the query's need for each signal. We define:

```text
w(q) = softmax(B z(q))
S(p | q) = w(q)^T x(p,q)
```

The matrix `B` is fit using pairwise preferences from graded relevance labels. For each same-query pair with labels `y_i > y_j`, minimize `log(1 + exp(-(S_i - S_j)))` plus L2 regularization. The implementation constrains `w` to the probability simplex through softmax. It does not yet learn or validate the query-context vector; the benchmark must supply a principled, reproducible context feature or this component must be learned using training data only.

Freshness may be represented with a predeclared exponential decay `F = exp(-ln(2) * age / half_life)`. A trust score must have an operational definition and provenance; it must not be described as factual correctness absent suitable labels.

## 3. Experimental plan

- **Data:** the pilot uses the TREC-COVID Round 5 qrels and matching CORD-19 2020-07-16 snapshot. CORD-19 use is restricted to text/data mining and the preprocessing filters article records to CC0/CC-BY metadata licenses. The local filtered set contains 50 topics, 9,359 judged candidate rows, and 4,914 unique candidate papers. The derived citation graph is sparse/incomplete: 25,216 edges across 16,603 eligible papers, resolving about 3% of bibliography entries. See `TREC_COVID_PROTOCOL.md` and `BENCHMARK_ASSESSMENT.md`.
- **Split:** seeded query-disjoint five-fold cross-validation; each query appears once in a test fold. Normalization and model fitting use training queries only.
- **Baselines:** BM25/text-match only, PageRank, query-induced HITS, equal-weight fusion, and a learned query-independent mixture. The trust signal is unavailable and held at zero, so this is a partial three-signal evaluation. The context features are heuristic and unvalidated.
- **Metrics:** macro NDCG@10 as primary, plus MAP/Recall@K as appropriate. Report paired per-query confidence intervals and a predeclared significance test.
- **Ablations:** the prototype now supports `--ablations`, removing one signal at a time and returning paired query-bootstrap intervals. The benchmark study must also compare against query-intent groups and measure sensitivity to noisy trust and timestamps.
- **Efficiency:** report training time, inference time per candidate/query, memory, graph size, and iteration/convergence settings.
- **Reproducibility:** publish preprocessing, feature provenance, data identifiers/terms, seeds, splits, hyperparameters, environment, and scripts. Do not redistribute restricted datasets.

## 4. Related work and novelty boundary

Existing research already studies multiple query-dependent ranking features and learned combinations. Topic-Sensitive PageRank already uses query or context to combine topic-biased PageRank vectors. Prior work also explicitly learns adaptive freshness/relevance trade-offs, models page freshness, and propagates source trust to combat web spam. In the directly relevant LongEval 2026 scientific retrieval task, participants already reported reranking BM25 with publication-recency and citation boosts. Thus the broad idea of combining PageRank with semantic, temporal, and quality signals is not sufficient to establish novelty. Any contribution would need to show what learned query-dependent gating adds beyond static citation/recency boosts, and establish that result on a permitted benchmark; even that narrower angle requires a fuller novelty review.

## 5. Results

**Real benchmark evaluation is in progress.** The preprocessing pass is complete, but no benchmark ranking results are reported yet. The `--demo` mode generates labels from a synthetic rule and is only a software sanity check. Neither synthetic results nor this small, filtered pilot can establish that ACPR beats Google or another deployed search engine.

## 6. Limitations

The current prototype consumes precomputed signals and does not implement a crawler, semantic encoder, or validated trust estimator. Public benchmark compatibility may require dropping one or more proposed signals. Query-intent features can leak labels if constructed carelessly. A public offline ranking benchmark cannot establish superiority over Google's private production ranking system.

## References

1. Page, L., Brin, S., Motwani, R., & Winograd, T. (1999). *The PageRank Citation Ranking: Bringing Order to the Web.* Stanford InfoLab technical report.
2. Macdonald, C., Santos, R. L. T., Ounis, I., & He, B. (2013). About learning models with multiple query-dependent features. *ACM Transactions on Information Systems, 31*(3). https://doi.org/10.1145/2493175.2493176
3. Dai, N., Shokouhi, M., & Davison, B. D. (2011). Learning to rank for freshness and relevance. In *Proceedings of SIGIR 2011*, 95–104. https://doi.org/10.1145/2009916.2009933
4. Haveliwala, T. H. (2002). Topic-sensitive PageRank. In *Proceedings of the 11th International World Wide Web Conference*. https://doi.org/10.1145/511446.511513
5. Gyöngyi, Z., García-Molina, H., & Pedersen, J. (2004). Combating web spam with TrustRank. In *Proceedings of the 30th International Conference on Very Large Data Bases*. https://vldb.org/conf/2004/RS15P3.PDF
6. Dai, N. & Davison, B. D. (2010). Capturing page freshness for web search. In *Proceedings of SIGIR 2010*, 871–872. https://doi.org/10.1145/1835449.1835658
7. Qin, T. & Liu, T.-Y. (2013). Introducing LETOR 4.0 datasets. arXiv:1306.2597. https://arxiv.org/abs/1306.2597
8. Microsoft Research. *Microsoft Learning to Rank Datasets.* Dataset description, feature list, and required agreement: https://www.microsoft.com/en-us/research/project/mslr/
9. National Institute of Standards and Technology. *Text REtrieval Conference (TREC) Data.* https://trec.nist.gov/data.html
10. CIR at LongEval 2026. *Ad-Hoc Scientific Retrieval, Topic Extraction From Query Logs, and User Simulation.* CLEF 2026 Working Notes. https://ceur-ws.org/Vol-4283/paper376.pdf

Verify all bibliographic details and add the directly relevant personalized-PageRank, trust/spam-ranking, and temporal-retrieval literature before submission.
