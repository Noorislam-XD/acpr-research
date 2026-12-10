# TREC-COVID pilot protocol

**Status:** preregistered implementation plan, before reading ranking results. This is a partial three-signal ACPR study, not a full four-signal test.

## Data and permitted use

- Use TREC-COVID Round 5 topics and the CORD-19 2020-07-16 snapshot with its matching Round 5 qrels.
- Use CORD-19 only for text/data mining under its dataset agreement. Restrict article-level signals and graph nodes to records whose CORD-19 metadata reports `CC0` or `CC-BY`. Do not redistribute corpus files, abstracts, full text, or query-document text.
- Exclude qrels grade `-1` as unjudged; retain graded relevance 0, 1, and 2.
- Data live outside the repository. Publish only source code, aggregate metrics, derived feature definitions, file hashes, and methods; do not check data or feature CSVs into Git.

The initial metadata screen found 16,603 unique eligible corpus documents; 16,333 have a parsed-text path. The filtered qrels retain 9,359 query-document judgments over 4,914 unique documents. All 50 topics retain at least one relevant document; each retains at least 85 judged candidates. Among retained candidate documents, 433 lack abstracts and 0 lack publication dates. BM25 falls back to title-only text for documents without abstracts.

## Signals

1. **Link:** PageRank on a directed citation graph whose source and destination documents are both eligible under the article-level license filter. Resolve references by normalized DOI first, then exact normalized title. Record graph coverage and matching method counts.
2. **Text match:** BM25 over eligible title-and-abstract text, using the topic's `query` field only. Parameters: `k1=1.2`, `b=0.75`. This is a lexical baseline, not a semantic embedding model.
3. **Freshness:** `exp(-ln(2) * age_days / 180)` as of 2020-07-16. Clamp dates later than the snapshot to age zero and report their count. Sensitivity runs should test 30-, 90-, and 365-day half-lives.
4. **Trust:** unavailable. Keep this signal at zero and label all results as partial three-signal ACPR. Do not treat citations, venue, or license as a trust/factuality score.

## Query context

Construct context from topic text only, never qrels or candidate outcomes. `need_link` and `need_freshness` use fixed lexical cue counts from query, question, and narrative; `need_semantic` is unique token count from query plus question divided by 12 and clipped to 1; `need_trust` uses a fixed clinical/reliability cue count. These are exploratory query descriptors, not validated measures of user intent. Report the cue definitions and avoid claims that they establish what users need.

## Evaluation

- **Split:** seeded five-fold query-disjoint cross-validation (`seed=7`). Every topic is held out once. All normalization and model fitting use only each fold's training topics.
- **Primary metric:** macro NDCG@10 on the filtered judged candidate pool.
- **Baselines:** BM25/text-match only, PageRank only, per-query HITS on the induced candidate graph, equal-weight fusion, and learned query-independent fusion. The provided TREC qrels are a pooled judgment set, so results are candidate-pool reranking results, not exhaustive retrieval results.
- **Uncertainty:** paired per-query bootstrap 95% intervals for ACPR minus each baseline, pooled across out-of-fold predictions; 4,000 resamples.
- **Ablations:** remove link, text-match, and freshness one at a time. The generic prototype also reports a trust ablation, but it is degenerate here because trust is constant zero; do not interpret it as evidence about trust.
- **Freshness sensitivity:** rerun with 30-, 90-, and 365-day half-lives. Keep the 180-day setting primary.
- **Reporting:** show the filtered qrel coverage, graph parse/reference coverage, all baseline scores, ACPR deltas and intervals, per-fold scores, training and preprocessing times, and limitations. Do not compare these results to Google's production search ranking.

## Reproduction command

After preprocessing has generated the local candidate and edge CSVs:

```powershell
python acpr.py D:\acpr_data\trec_covid\candidates.csv --edges D:\acpr_data\trec_covid\edges.csv --folds 5 --seed 7 --epochs 350 --ablations --output D:\acpr_data\trec_covid\results.json
```

The generated manifest records exact source and output hashes and preprocessing counts. Results are not available yet; do not cite synthetic demo scores as experimental evidence.
