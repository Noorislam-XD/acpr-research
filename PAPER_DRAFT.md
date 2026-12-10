# An Empirical Study of Adaptive Contextual Fusion for Web Ranking

**Status:** working manuscript with an exploratory, license-filtered TREC-COVID pilot; no claim of algorithmic novelty or deployment superiority.

**Authors:** To be confirmed by the actual contributors. Do not submit with invented names, affiliations, or claims.

## Abstract

Web ranking systems combine multiple signals, and prior work has studied query-dependent learning-to-rank features, topic-sensitive PageRank, and adaptive freshness/relevance trade-offs. This work evaluates a transparent softmax mixture over link importance, lexical text match, freshness, and a source-quality signal on a license-filtered TREC-COVID/CORD-19 benchmark. The weights are conditioned on heuristic query-context features and fit with pairwise logistic loss. In a five-fold query-disjoint evaluation repeated over four seeds, this partial three-signal model did not improve over equal-weight fusion (macro NDCG@10 0.434 vs. 0.472); its difference from BM25 was uncertain. Trust was unavailable and held at zero. The results do not establish novelty or improvement over production search systems. They motivate further evaluation of whether contextual gating adds value beyond simple fixed fusion.

## 1. Research question

Does a learned query-contextual combination of four precomputed signals improve ranking quality on unseen queries compared with PageRank alone and a fixed mixture, when all methods share the same candidate set and data split?

The hypothesis is empirical and may be rejected. A contribution claim will only be made if a literature review identifies a specific gap and experiments establish a reproducible improvement.

## 2. Method

For query `q` and candidate page `p`, let `x(p,q) = [L, R, F, T]` be link, semantic, freshness, and trust/source-quality scores. Let `z(q)` encode the query's need for each signal. We define:

```text
w(q) = softmax(B z(q))
S(p | q) = w(q)^T x(p,q)
```

The matrix `B` is fit using pairwise preferences from graded relevance labels. For each same-query pair with labels `y_i > y_j`, minimize `log(1 + exp(-(S_i - S_j)))` plus L2 regularization. The implementation constrains `w` to the probability simplex through softmax. Default optimization settings are 350 epochs, learning rate 1.0 with the implementation's decay schedule, L2=0.02, and 1,024 sampled preference pairs per epoch. It does not yet learn or validate the query-context vector; the benchmark must supply a principled, reproducible context feature or this component must be learned using training data only.

Freshness may be represented with a predeclared exponential decay `F = exp(-ln(2) * age / half_life)`. A trust score must have an operational definition and provenance; it must not be described as factual correctness absent suitable labels.

## 3. Experimental plan

- **Data:** the pilot uses the TREC-COVID Round 5 qrels and matching CORD-19 2020-07-16 snapshot. CORD-19 use is restricted to text/data mining and the preprocessing filters article records to CC0/CC-BY metadata licenses. The local filtered set contains 50 topics, 9,359 judged candidate rows, and 4,914 unique candidate papers. The derived citation graph is sparse/incomplete: 25,216 edges across 16,603 eligible papers, resolving about 3% of bibliography entries. See `TREC_COVID_PROTOCOL.md` and `BENCHMARK_ASSESSMENT.md`.
- **Split:** seeded query-disjoint five-fold cross-validation, repeated with seeds 7, 13, 31, and 43; each query appears once in a test fold per seed. Normalization and model fitting use training queries only.
- **Baselines:** BM25/text-match only, PageRank, query-induced HITS, equal-weight fusion, and a learned query-independent mixture. The trust signal is unavailable and held at zero, so this is a partial three-signal evaluation. The context features are heuristic and unvalidated.
- **Metrics:** macro NDCG@10 as primary, plus MAP/Recall@K as appropriate. Report paired per-query confidence intervals and a predeclared significance test.
- **Ablations:** the prototype now supports `--ablations`, removing one signal at a time and returning paired query-bootstrap intervals. The benchmark study must also compare against query-intent groups and measure sensitivity to noisy trust and timestamps.
- **Efficiency:** report training time, inference time per candidate/query, memory, graph size, and iteration/convergence settings.
- **Reproducibility:** publish preprocessing, feature provenance, data identifiers/terms, seeds, splits, hyperparameters, environment, and scripts. Do not redistribute restricted datasets.

## 4. Related work and novelty boundary

Existing research already studies multiple query-dependent ranking features and learned combinations. Topic-Sensitive PageRank already uses query or context to combine topic-biased PageRank vectors. Prior work also explicitly learns adaptive freshness/relevance trade-offs, models page freshness, and propagates source trust to combat web spam. In the directly relevant LongEval 2026 scientific retrieval task, participants already reported reranking BM25 with publication-recency and citation boosts. Thus the broad idea of combining PageRank with semantic, temporal, and quality signals is not sufficient to establish novelty. Any contribution would need to show what learned query-dependent gating adds beyond static citation/recency boosts, and establish that result on a permitted benchmark; even that narrower angle requires a fuller novelty review.

## 5. Results

The primary results and reproducibility fingerprints are documented in [RESULTS_TREC_COVID.md](RESULTS_TREC_COVID.md). The 180-day freshness setting used five-fold query-disjoint cross-validation over four seeds. Each seed tested all 50 queries once; we average the four held-out NDCG values per query, then compute macro means and paired query-bootstrap intervals over the 50 query means (4,000 resamples). Values are exploratory estimates on the license-filtered judged candidate pool.

| Method | Mean NDCG@10 |
| --- | ---: |
| Equal-weight fusion | 0.472 |
| Learned static fusion | 0.463 |
| BM25 only | 0.452 |
| Adaptive ACPR (partial three-signal) | 0.434 |
| HITS authority | 0.335 |
| PageRank | 0.196 |

Paired adaptive-minus-baseline query-bootstrap 95% intervals were: equal fusion **−0.038 [−0.077, −0.002]**; learned static fusion **−0.029 [−0.063, 0.004]**; BM25 **−0.018 [−0.082, 0.047]**; HITS **+0.099 [+0.016, +0.174]**; PageRank **+0.237 [+0.162, +0.315]**. On this pilot, ACPR did not improve on equal fusion or BM25. It exceeded the graph-only baselines, but the extracted graph was sparse and incomplete, so that comparison is limited.

At seed 7, the 30-, 90-, 180-, and 365-day freshness half-lives produced ACPR NDCG@10 of 0.426, 0.420, 0.435, and 0.453, respectively. Equal fusion scored 0.434, 0.459, 0.472, and 0.484; BM25 scored 0.452 at all four settings. ACPR did not exceed equal fusion at any tested half-life. The 180-day multi-seed estimate above is the primary result; this sensitivity table uses one seed and is exploratory.

At the 180-day seed-7 setting, removing link changed ACPR NDCG from 0.4353 to 0.4338 (full-minus-ablated **+0.0014**, 95% interval [−0.0002, +0.0045]); removing text match reduced it to 0.4045 (**+0.0308**, [−0.0033, +0.0643]); removing freshness raised it to 0.4531 (**−0.0178**, [−0.0846, +0.0443]). The trust ablation is degenerate because the trust feature is constant zero.

These results do not support the initial hypothesis that adaptive weighting improves over fixed fusion on this dataset. The sample is small (50 topics), the judgment pool is incomplete, 86.5% of qrel rows were removed by the conservative article-license filter, the citation graph resolves only about 3% of bibliography entries to permitted corpus documents, query-context values are hand-designed heuristics, and trust is absent. This is a partial reranking study, not exhaustive retrieval and not evidence about Google Search. Synthetic demo numbers remain software sanity checks only. The multi-seed 180-day result uses `acpr.py` SHA-256 `7b97d16bdc783ea26c15b9f6e57162a184ce764f21fc35364e7f4b6ae717677a` (source commit `c5f9824`); input and preprocessing hashes are recorded in the local manifest and run outputs.

## 6. Limitations

The current prototype consumes precomputed signals and does not implement a crawler, semantic encoder, or validated trust estimator. The TREC-COVID pilot uses BM25 as a lexical text signal and has no trust feature. The dataset is restricted to 50 topics and a conservative license-filtered judgment pool; the citation graph has low coverage. Query-intent features can leak labels if constructed carelessly. A public offline ranking benchmark cannot establish superiority over Google's private production ranking system. The full experiment used source commit `c5f9824`; the current source exposes the same optimizer defaults but the full benchmark was not rerun on that later snapshot.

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
11. Voorhees, E. et al. (2020). TREC-COVID: Constructing a pandemic information retrieval test collection. *SIGIR Forum, 54*(1). https://doi.org/10.1145/3451964.3451965
12. Wang, L. L. et al. (2020). CORD-19: The COVID-19 Open Research Dataset. *Proceedings of the 1st Workshop on NLP for COVID-19 at ACL 2020*. https://aclanthology.org/2020.nlpcovid19-acl.1/

Before submission, verify all bibliographic details, complete a focused novelty review, report compute costs, and add actual author names and affiliations. Do not invent authorship or affiliations. The current draft is not submission-ready.
