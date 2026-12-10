# ACPR research prototype

Adaptive Contextual PageRank (ACPR) is the working name for an experiment in query-contextual fusion of link importance, semantic match, freshness, and a separately defined trust signal. This is a prototype, not an established algorithm and not evidence of an improvement over PageRank or Google Search.

## Research framing

Combining link, content, temporal, and quality signals is established information-retrieval practice. Query-contextual PageRank itself was studied as Topic-Sensitive PageRank, and learned query-dependent feature fusion and adaptive freshness/relevance trade-offs also have prior work. The current ACPR formula is therefore **not established as a new algorithm**. The responsible near-term contribution is an empirical study: **does this particular, transparent four-signal gating model improve held-out ranking quality over strong link-only and fixed-fusion baselines, under a clean query-disjoint evaluation?** Any novelty claim must wait for a complete literature review and suitable experiments.

An exploratory license-filtered TREC-COVID pilot is now complete. The partial three-signal model did not outperform equal-weight fusion. See [the aggregate results and limitations](RESULTS_TREC_COVID.md), [the manuscript draft](PAPER_DRAFT.md), and [the protocol](TREC_COVID_PROTOCOL.md). The corpus and per-run predictions remain local and are not included here.

## License

The code in this repository is licensed under the [MIT License](LICENSE). This license applies to the project code and documentation; it does not grant rights to the TREC-COVID or CORD-19 datasets.

## Model

For query `q`, let `z(q)` be a four-value context vector in `[0,1]` indicating the relative need for link authority, semantic match, freshness, and trust. Let `x(p,q)` contain the corresponding normalized candidate-page signals. The adaptive mixture is:

```text
w(q) = softmax(B z(q))
score(p | q) = dot(w(q), x(p,q))
```

The matrix `B` is learned on training queries by pairwise logistic loss over judged document preferences, with L2 regularization. All four weights are nonnegative and sum to one. Query groups must be split before training so no query appears in both training and evaluation.

This initial version consumes precomputed semantic and trust scores. It does not infer factual truth. A real experiment must document score provenance, normalize signals using training data only, and avoid using relevance judgments to construct features. Training samples up to 1,024 non-tied document pairs per epoch, choosing queries uniformly so large query groups do not dominate; it does not materialize all O(n²) pairs. All randomness is seeded.

## Run the pipeline

Python 3.10+; standard library only.

```powershell
python acpr.py --demo
python acpr.py --demo --repeats 5
python acpr.py judged_candidates.csv
python acpr.py judged_candidates.csv --edges web_edges.csv
python acpr.py judged_candidates.csv --repeats 5
python acpr.py judged_candidates.csv --repeats 5 --output results/run.json
python acpr.py judged_candidates.csv --repeats 5 --ablations --output results/ablations.json
python acpr.py judged_candidates.csv --folds 5 --ablations --edges web_edges.csv --output results/five-fold.json
```

`--demo` generates toy labels from a known synthetic rule. It only checks that the optimization/evaluation pipeline executes; its scores are **not research evidence**.

`--output` saves the same JSON printed to the console, including the Python version, code SHA-256, input CSV and optional edge-list hashes, seed, epochs, learning rate, L2 regularization, preference pairs per epoch, repeat/fold settings, NDCG cutoff, and bootstrap count. Keep the result JSON with the exact input files and record the dataset terms and preprocessing separately. The hash proves file identity, not dataset permission or scientific validity.

`--ablations` trains four additional adaptive models, each with one signal removed, and reports macro NDCG@10 plus paired query-bootstrap intervals for the full-model minus ablated-model difference. It also reports per-ablation and total ablation training time. The option multiplies training time and should be enabled for research runs, not quick smoke checks. A positive delta means removing that signal reduced NDCG on that split; an interval spanning zero is inconclusive.

For a non-overlapping evaluation, `--folds K` assigns every query to exactly one held-out fold and aggregates out-of-fold NDCG and paired query-bootstrap intervals. `--folds` takes precedence over `--repeats`. Fold models fit normalization and ranking weights using only their training queries.

Candidate CSV columns:

```text
query_id,doc_id,relevance,link,semantic,freshness,trust,need_link,need_semantic,need_freshness,need_trust
```

Signal fields must be finite numbers; ACPR fits a min-max scaler on training queries only and clips held-out values to the training range. Query-context fields must be finite numbers in `[0,1]` and identical for all candidates belonging to the same query. Relevance is a graded label (`0` means not relevant). `link` should be a PageRank score; `semantic` should be a documented query/page similarity; `freshness` should follow a stated timestamp and decay policy; `trust` must come from a declared, auditable source-quality definition. Do not treat the word “trust” as a factuality detector.

Optional HITS edge CSV:

```text
source,target
doc-1,doc-2
```

The evaluator reports macro NDCG@10 for PageRank, the semantic/text-match signal alone, an equal-weight mixture, a learned query-independent four-signal mixture, and learned ACPR; with `--edges`, it also computes per-query HITS authority over the induced graph of that query's candidates. When the semantic feature is BM25, `semantic_only` is the BM25 baseline. It reports paired query-bootstrap 95% confidence intervals for ACPR's NDCG difference from each baseline. `--repeats N` runs N seeded query-disjoint holdouts and summarizes mean/min/max NDCG; test queries can overlap across repeat splits, so these are a stability check rather than independent-fold estimates. `--folds K` provides non-overlapping out-of-fold evaluation. `--ablations` tests the contribution of each signal within ACPR. This remains an initial scaffold: a permitted benchmark and full computational-cost reporting are still required for a paper-quality claim.

## Current limitations

- The proposed four-signal blend and query-dependent feature weighting have prior art. ACPR is a research label, not a novelty claim.
- LongEval 2026 participants have already reported BM25 reranking with citation and publication-recency boosts; those ingredients alone are not a contribution.
- No real benchmark is bundled. The public dataset, licenses/terms, feature extraction, split, and qrels must be selected and documented before reporting efficacy.
- HITS runs on the supplied induced candidate graph; that scope must match the PageRank graph for a fair comparison.
- Semantic and trust feature generation is outside this prototype.
- The train/test split is one deterministic holdout; bootstrap intervals cover query variation within that split, not variation across split choices.
- No claim about Google's private ranking system is made.

## Planned research steps

1. Complete a systematic related-work review and sharpen a falsifiable hypothesis.
2. Choose a public benchmark whose graph features, query relevance labels, timestamps, and trust/spam signals can be aligned without leakage.
3. Pre-register data filters, query-level splits, baselines, metrics, and significance procedure.
4. Implement train-only normalization, repeated query-disjoint evaluation, ablations, and runtime/memory measurements.
5. Write a paper with limitations and reproducibility instructions; release only after checking dataset permissions and author/affiliation details.

## References to start the review

- Google, [A guide to Google Search ranking systems](https://developers.google.com/search/docs/ranking/ranking-systems-guide) (describes PageRank as continuing within Google's core ranking systems; it does not disclose its complete formula).
- Macdonald et al., [About learning models with multiple query-dependent features](https://doi.org/10.1145/2493175.2493176), ACM TOIS 31(3), 2013.
- Dai, Shokouhi & Davison, [Learning to Rank for Freshness and Relevance](https://doi.org/10.1145/2009916.2009933), SIGIR 2011.
- Haveliwala, [Topic-Sensitive PageRank](https://doi.org/10.1145/511446.511513), WWW 2002. This work already uses query/context to combine topic-biased PageRank vectors.
- Gyöngyi, García-Molina & Pedersen, [Combating Web Spam with TrustRank](https://vldb.org/conf/2004/RS15P3.PDF), VLDB 2004.
- Dai & Davison, [Capturing Page Freshness for Web Search](https://doi.org/10.1145/1835449.1835658), SIGIR 2010.
- NIST, [Text REtrieval Conference data collections](https://trec.nist.gov/data.html), including Web Track collections and relevance judgments.
- Liu et al., [LETOR 4.0 datasets](https://arxiv.org/abs/1306.2597), a learning-to-rank benchmark built from Gov2 and TREC query sets.

### Benchmark selection note

Potential datasets have different gaps and terms. [MSLR-WEB10K](https://www.microsoft.com/en-us/research/project/mslr/) provides query-url features, graded relevance labels, PageRank (feature 130), and page-quality classifier outputs (features 132–133), but no explicit timestamp or raw query text; Microsoft also requires agreement acceptance. [TREC-COVID](https://ir.nist.gov/trec-covid/data.html) has query descriptions, graded judgments, and chronological CORD-19 snapshots; CORD-19's agreement permits text/data mining and derivatives for that purpose, while individual article licenses vary. Its citation graph would need extraction and validation. Do not download or use either dataset until the researcher has reviewed and accepted the applicable terms. Neither currently establishes a complete four-signal benchmark.

See [BENCHMARK_ASSESSMENT.md](BENCHMARK_ASSESSMENT.md) for a comparison with the LongEval 2025 web and 2026 scientific retrieval datasets. The 2026 task's own baselines include BM25 and Qwen3-Embedding-4B, and it provides citation timestamps across snapshots. However, as checked 2026-12-11, the TU Wien record still identifies itself as an unpublished preview and shows a blank license field. It is not being used pending publication and clear reuse terms.
