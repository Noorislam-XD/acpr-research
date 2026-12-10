"""Adaptive Contextual PageRank research prototype.

This module is an evaluation scaffold, not a production search engine. It ranks
candidate documents from four supplied signals and learns query-contextual
mixture weights using pairwise relevance judgments.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

SIGNALS = ("link", "semantic", "freshness", "trust")
INTENTS = ("need_link", "need_semantic", "need_freshness", "need_trust")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class Candidate:
    query_id: str
    doc_id: str
    relevance: float
    signals: tuple[float, float, float, float]
    context: tuple[float, float, float, float]


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-min(x, 700.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -700.0))
    return z / (1.0 + z)


def _softmax(values: Sequence[float]) -> tuple[float, ...]:
    peak = max(values)
    exps = [math.exp(max(-700.0, value - peak)) for value in values]
    total = sum(exps)
    return tuple(value / total for value in exps)


def page_rank(nodes: Iterable[str], edges: Iterable[tuple[str, str]], damping: float = 0.85,
              tolerance: float = 1e-12, max_iterations: int = 200) -> dict[str, float]:
    """Compute classic PageRank with uniform teleportation and dangling repair."""
    node_list = sorted(set(nodes))
    n = len(node_list)
    if n == 0:
        return {}
    if not 0.0 <= damping < 1.0:
        raise ValueError("damping must be in [0, 1)")
    outgoing: dict[str, set[str]] = {node: set() for node in node_list}
    for source, target in edges:
        if source in outgoing and target in outgoing:
            outgoing[source].add(target)
    score = {node: 1.0 / n for node in node_list}
    for _ in range(max_iterations):
        dangling_mass = sum(score[node] for node in node_list if not outgoing[node])
        base = (1.0 - damping + damping * dangling_mass) / n
        updated = {node: base for node in node_list}
        for source, targets in outgoing.items():
            if targets:
                share = damping * score[source] / len(targets)
                for target in targets:
                    updated[target] += share
        delta = sum(abs(updated[node] - score[node]) for node in node_list)
        score = updated
        if delta < tolerance:
            break
    return score


def hits_authority(nodes: Iterable[str], edges: Iterable[tuple[str, str]],
                   tolerance: float = 1e-10, max_iterations: int = 200) -> dict[str, float]:
    """Compute normalized HITS authority scores on a supplied graph snapshot."""
    node_list = sorted(set(nodes))
    incoming: dict[str, set[str]] = {node: set() for node in node_list}
    outgoing: dict[str, set[str]] = {node: set() for node in node_list}
    for source, target in edges:
        if source in outgoing and target in incoming:
            outgoing[source].add(target)
            incoming[target].add(source)

    def normalize(values):
        norm = math.sqrt(sum(value * value for value in values.values()))
        return ({node: value / norm for node, value in values.items()} if norm
                else {node: 0.0 for node in values})

    authority = {node: 1.0 for node in node_list}
    for _ in range(max_iterations):
        hubs = normalize({node: sum(authority[target] for target in outgoing[node]) for node in node_list})
        updated = normalize({node: sum(hubs[source] for source in incoming[node]) for node in node_list})
        delta = sum(abs(updated[node] - authority[node]) for node in node_list)
        authority = updated
        if delta < tolerance:
            break
    return authority


def query_hits_scores(candidates: Sequence[Candidate], edges: Iterable[tuple[str, str]]) -> dict[str, dict[str, float]]:
    """Compute one HITS authority vector per query on its induced candidate graph."""
    candidate_ids = {row.doc_id for row in candidates}
    outgoing: dict[str, list[str]] = {}
    for source, target in edges:
        if source in candidate_ids and target in candidate_ids:
            outgoing.setdefault(source, []).append(target)
    results = {}
    for query_id, rows in _group(candidates).items():
        nodes = {row.doc_id for row in rows}
        query_edges = [(source, target) for source in nodes for target in outgoing.get(source, ()) if target in nodes]
        results[query_id] = hits_authority(nodes, query_edges)
    return results


def freshness_score(age_days: float, half_life_days: float) -> float:
    """Exponential freshness in [0, 1], where half_life maps to score 0.5."""
    if age_days < 0 or half_life_days <= 0:
        raise ValueError("age_days must be nonnegative and half_life_days positive")
    return math.exp(-math.log(2.0) * age_days / half_life_days)


def _read_rows(path: Path) -> list[Candidate]:
    candidates = []
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"query_id", "doc_id", "relevance", *SIGNALS, *INTENTS}
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"CSV missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            signals = tuple(float(row[name]) for name in SIGNALS)
            context = tuple(float(row[name]) for name in INTENTS)
            if any(not math.isfinite(x) for x in signals):
                raise ValueError("signal columns must contain finite values")
            if any(not math.isfinite(x) or x < 0 or x > 1 for x in context):
                raise ValueError("query-context columns must be finite values in [0, 1]")
            relevance = float(row["relevance"])
            if not math.isfinite(relevance):
                raise ValueError("relevance labels must be finite")
            if relevance < 0:
                raise ValueError("relevance labels must be nonnegative for NDCG gain calculation")
            candidates.append(Candidate(row["query_id"], row["doc_id"], relevance, signals, context))
    if not candidates:
        raise ValueError("CSV contains no candidate rows")
    grouped = _group(candidates)
    for query_id, rows in grouped.items():
        if len({row.context for row in rows}) != 1:
            raise ValueError(f"query context must be constant across candidates (query {query_id})")
        if len({row.doc_id for row in rows}) != len(rows):
            raise ValueError(f"doc_id values must be unique within each query (query {query_id})")
    return candidates


def scale_from_training(train: Sequence[Candidate], other: Sequence[Candidate]):
    """Min-max scale each signal using training candidates only; clip held-out values."""
    bounds = []
    for index in range(4):
        values = [row.signals[index] for row in train]
        low, high = min(values), max(values)
        bounds.append((low, high))
    def transform(rows):
        scaled = []
        for row in rows:
            values = tuple(0.0 if high == low else min(1.0, max(0.0, (row.signals[i] - low) / (high - low)))
                           for i, (low, high) in enumerate(bounds))
            scaled.append(Candidate(row.query_id, row.doc_id, row.relevance, values, row.context))
        return scaled
    return transform(train), transform(other), bounds


def _score(candidate: Candidate, weights: Sequence[float]) -> float:
    return sum(x * w for x, w in zip(candidate.signals, weights))


def _mask_signal(candidates: Sequence[Candidate], index: int) -> list[Candidate]:
    return [Candidate(row.query_id, row.doc_id, row.relevance,
                      tuple(0.0 if i == index else value for i, value in enumerate(row.signals)),
                      row.context) for row in candidates]


def _group(candidates: Sequence[Candidate]) -> dict[str, list[Candidate]]:
    grouped: dict[str, list[Candidate]] = {}
    for candidate in candidates:
        grouped.setdefault(candidate.query_id, []).append(candidate)
    return grouped


def _weight_gradient(signals: Sequence[float], context: Sequence[float], weights: Sequence[float]):
    score = _score(Candidate("", "", 0, tuple(signals), tuple(context)), weights)
    return [[weights[j] * (signals[j] - score) * context[k] for k in range(4)] for j in range(4)]


def fit_adaptive_weights(candidates: Sequence[Candidate], epochs: int = 350, learning_rate: float = 1.0,
                         l2: float = 0.02, seed: int = 7,
                         pairs_per_epoch: int = 1024) -> list[list[float]]:
    """Fit softmax(B @ query_context) with pairwise logistic loss.

    Split queries before calling this function: candidates passed here must be
    training queries only. Pairwise comparisons never cross query boundaries.
    """
    rng = random.Random(seed)
    matrix = [[rng.uniform(-0.015, 0.015) for _ in range(4)] for _ in range(4)]
    query_groups = [rows for rows in _group(candidates).values()
                    if len({row.relevance for row in rows}) > 1]
    if not query_groups:
        raise ValueError("training data needs at least one non-tied relevance pair")
    for epoch in range(epochs):
        grad = [[0.0] * 4 for _ in range(4)]
        batch = []
        attempts = 0
        while len(batch) < pairs_per_epoch and attempts < pairs_per_epoch * 20:
            attempts += 1
            rows = rng.choice(query_groups)
            preferred, other = rng.sample(rows, 2)
            if preferred.relevance == other.relevance:
                continue
            if preferred.relevance < other.relevance:
                preferred, other = other, preferred
            batch.append((preferred, other))
        if not batch:
            raise ValueError("could not sample any non-tied preference pairs")
        for preferred, other in batch:
            w = _softmax([sum(matrix[j][k] * preferred.context[k] for k in range(4)) for j in range(4)])
            difference = _score(preferred, w) - _score(other, w)
            factor = -_sigmoid(-difference)
            gp = _weight_gradient(preferred.signals, preferred.context, w)
            go = _weight_gradient(other.signals, preferred.context, w)
            for j in range(4):
                for k in range(4):
                    grad[j][k] += factor * (gp[j][k] - go[j][k]) / len(batch)
        rate = learning_rate / math.sqrt(1.0 + epoch / 40.0)
        for j in range(4):
            for k in range(4):
                grad[j][k] += l2 * matrix[j][k]
                matrix[j][k] -= rate * grad[j][k]
    return matrix


def adaptive_weights(matrix: Sequence[Sequence[float]], context: Sequence[float]) -> tuple[float, ...]:
    return _softmax([sum(matrix[j][k] * context[k] for k in range(4)) for j in range(4)])


def ndcg(rows: Sequence[Candidate], scores: dict[str, float], k: int = 10) -> float:
    ordered = sorted(rows, key=lambda row: (-scores[row.doc_id], row.doc_id))[:k]
    ideal = sorted(rows, key=lambda row: (-row.relevance, row.doc_id))[:k]
    def dcg(ranked):
        return sum((2.0 ** row.relevance - 1.0) / math.log2(position + 2.0)
                   for position, row in enumerate(ranked))
    best = dcg(ideal)
    return dcg(ordered) / best if best > 0 else 0.0


def evaluate(candidates: Sequence[Candidate], matrix: Sequence[Sequence[float]] | None = None,
             k: int = 10, hits_by_query: dict[str, dict[str, float]] | None = None) -> dict[str, float]:
    grouped = _group(candidates)
    methods = {"pagerank": [], "semantic_only": [], "fixed_equal": [], "acpr_adaptive": []}
    for rows in grouped.values():
        methods["pagerank"].append(ndcg(rows, {r.doc_id: r.signals[0] for r in rows}, k))
        methods["semantic_only"].append(ndcg(rows, {r.doc_id: r.signals[1] for r in rows}, k))
        methods["fixed_equal"].append(ndcg(rows, {r.doc_id: sum(r.signals) / 4 for r in rows}, k))
        if hits_by_query is not None:
            query_hits = hits_by_query.get(rows[0].query_id, {})
            methods.setdefault("hits_authority", []).append(
                ndcg(rows, {r.doc_id: query_hits.get(r.doc_id, 0.0) for r in rows}, k))
        if matrix is not None:
            # The context is query-level by data contract. Use the first row.
            weights = adaptive_weights(matrix, rows[0].context)
            methods["acpr_adaptive"].append(ndcg(rows, {r.doc_id: _score(r, weights) for r in rows}, k))
    return {name: sum(values) / len(values) if values else float("nan")
            for name, values in methods.items() if name != "acpr_adaptive" or matrix is not None}


def evaluate_with_uncertainty(candidates: Sequence[Candidate], matrix: Sequence[Sequence[float]],
                              fixed_weights: Sequence[float],
                              hits_by_query: dict[str, dict[str, float]] | None = None, k: int = 10,
                              seed: int = 19, bootstrap_samples: int = 4000) -> dict:
    """Return macro NDCG and paired query-bootstrap CIs for ACPR deltas."""
    per_query: dict[str, dict[str, float]] = {}
    for query_id, rows in _group(candidates).items():
        weights = adaptive_weights(matrix, rows[0].context)
        scores = {
            "pagerank": {r.doc_id: r.signals[0] for r in rows},
            "semantic_only": {r.doc_id: r.signals[1] for r in rows},
            "fixed_equal": {r.doc_id: sum(r.signals) / 4 for r in rows},
            "fixed_learned": {r.doc_id: _score(r, fixed_weights) for r in rows},
            "acpr_adaptive": {r.doc_id: _score(r, weights) for r in rows},
        }
        if hits_by_query is not None:
            query_hits = hits_by_query.get(query_id, {})
            scores["hits_authority"] = {r.doc_id: query_hits.get(r.doc_id, 0.0) for r in rows}
        per_query[query_id] = {name: ndcg(rows, values, k) for name, values in scores.items()}
    methods = sorted(next(iter(per_query.values()))) if per_query else []
    means = {name: sum(row[name] for row in per_query.values()) / len(per_query) for name in methods}
    rng = random.Random(seed)
    ids = list(per_query)
    intervals = {}
    for baseline in methods:
        if baseline == "acpr_adaptive":
            continue
        deltas = [per_query[q]["acpr_adaptive"] - per_query[q][baseline] for q in ids]
        samples = []
        for _ in range(bootstrap_samples):
            samples.append(sum(deltas[rng.randrange(len(deltas))] for _ in deltas) / len(deltas))
        samples.sort()
        intervals[baseline] = {
            "mean_delta": sum(deltas) / len(deltas),
            "ci95_low": samples[int(0.025 * (bootstrap_samples - 1))],
            "ci95_high": samples[int(0.975 * (bootstrap_samples - 1))],
        }
    return {"macro_ndcg_at_k": means, "paired_query_bootstrap_acpr_delta_ci95": intervals,
            "per_query_ndcg": per_query, "queries": len(ids), "bootstrap_samples": bootstrap_samples}


def _split_queries(candidates: Sequence[Candidate], test_fraction: float, seed: int):
    query_ids = sorted(_group(candidates))
    if len(query_ids) < 4:
        raise ValueError("need at least four distinct queries for a train/test split")
    random.Random(seed).shuffle(query_ids)
    test_count = max(1, round(len(query_ids) * test_fraction))
    if test_count >= len(query_ids):
        test_count = len(query_ids) - 1
    test_ids = set(query_ids[:test_count])
    return ([c for c in candidates if c.query_id not in test_ids],
            [c for c in candidates if c.query_id in test_ids])


def synthetic_demo(seed: int = 43, query_count: int = 80, docs_per_query: int = 20) -> list[Candidate]:
    """Create a toy data set to verify the pipeline; not evidence of efficacy."""
    rng = random.Random(seed)
    rows = []
    for q in range(query_count):
        intent = q % 4
        context = tuple(1.0 if i == intent else 0.0 for i in range(4))
        for d in range(docs_per_query):
            signals = tuple(rng.random() for _ in range(4))
            latent = signals[intent]
            noisy = latent + rng.gauss(0, 0.16)
            relevance = 3 if noisy > 0.72 else 2 if noisy > 0.52 else 1 if noisy > 0.34 else 0
            rows.append(Candidate(str(q), f"q{q}-d{d}", relevance, signals, context))
    return rows


def run(candidates: Sequence[Candidate], test_fraction: float = 0.25, seed: int = 7,
        epochs: int = 350, hits_by_query: dict[str, dict[str, float]] | None = None,
        ablations: bool = False, test_query_ids: set[str] | None = None,
        learning_rate: float = 1.0, l2: float = 0.02, pairs_per_epoch: int = 1024) -> dict:
    if test_query_ids is None:
        train, test = _split_queries(candidates, test_fraction, seed)
    else:
        unknown = test_query_ids - set(_group(candidates))
        if unknown:
            raise ValueError(f"test query IDs absent from data: {', '.join(sorted(unknown))}")
        train = [row for row in candidates if row.query_id not in test_query_ids]
        test = [row for row in candidates if row.query_id in test_query_ids]
        if not train or not test:
            raise ValueError("query-disjoint fold must have non-empty train and test queries")
    train, test, signal_scaling = scale_from_training(train, test)
    started = time.perf_counter()
    matrix = fit_adaptive_weights(train, epochs=epochs, learning_rate=learning_rate, l2=l2,
                                  seed=seed, pairs_per_epoch=pairs_per_epoch)
    fixed_context = (0.25, 0.25, 0.25, 0.25)
    fixed_train = [Candidate(row.query_id, row.doc_id, row.relevance, row.signals, fixed_context) for row in train]
    fixed_matrix = fit_adaptive_weights(fixed_train, epochs=epochs, learning_rate=learning_rate, l2=l2,
                                        seed=seed, pairs_per_epoch=pairs_per_epoch)
    fixed_weights = adaptive_weights(fixed_matrix, fixed_context)
    train_seconds = time.perf_counter() - started
    result = {
        "protocol": "query-disjoint split; pairwise logistic training; macro NDCG@10",
        "train_queries": len(_group(train)), "test_queries": len(_group(test)),
        "signal_scaling_min_max_fit_on_train": {name: bounds for name, bounds in zip(SIGNALS, signal_scaling)},
        "train_seconds": train_seconds,
        "mean_weights_by_intent_probe": {
            intent: adaptive_weights(matrix, tuple(1.0 if i == j else 0.0 for i in range(4)))
            for j, intent in enumerate(INTENTS)
        },
        "fixed_learned_weights": fixed_weights,
        "test_evaluation": evaluate_with_uncertainty(test, matrix, fixed_weights, hits_by_query, 10, seed),
    }
    if ablations:
        ablation_started = time.perf_counter()
        full_by_query = {}
        for query_id, rows in _group(test).items():
            weights = adaptive_weights(matrix, rows[0].context)
            full_by_query[query_id] = ndcg(rows, {row.doc_id: _score(row, weights) for row in rows}, 10)
        ablation_results = {}
        for index, signal_name in enumerate(SIGNALS):
            ablated_train = _mask_signal(train, index)
            ablated_test = _mask_signal(test, index)
            fit_started = time.perf_counter()
            ablated_matrix = fit_adaptive_weights(ablated_train, epochs=epochs, learning_rate=learning_rate,
                                                  l2=l2, seed=seed, pairs_per_epoch=pairs_per_epoch)
            fit_seconds = time.perf_counter() - fit_started
            per_query = {}
            for query_id, rows in _group(ablated_test).items():
                weights = adaptive_weights(ablated_matrix, rows[0].context)
                per_query[query_id] = ndcg(rows, {row.doc_id: _score(row, weights) for row in rows}, 10)
            deltas = [full_by_query[query_id] - per_query[query_id] for query_id in full_by_query]
            rng = random.Random(seed + 29 + index)
            samples = sorted(sum(deltas[rng.randrange(len(deltas))] for _ in deltas) / len(deltas)
                             for _ in range(4000))
            ablation_results[signal_name] = {
                "macro_ndcg_at_10": sum(per_query.values()) / len(per_query),
                "full_minus_ablated_delta": sum(deltas) / len(deltas),
                "paired_query_bootstrap_delta_ci95": [samples[99], samples[3899]],
                "queries": len(per_query),
                "bootstrap_samples": len(samples),
                "train_seconds": fit_seconds,
                "per_query_ndcg": per_query,
            }
        result["adaptive_signal_ablations"] = ablation_results
        result["ablation_total_seconds"] = time.perf_counter() - ablation_started
    return result


def run_repeated(candidates: Sequence[Candidate], repeats: int = 5, test_fraction: float = 0.25,
                 seed: int = 7, epochs: int = 350,
                 hits_edges: Sequence[tuple[str, str]] | None = None,
                 ablations: bool = False, learning_rate: float = 1.0,
                 l2: float = 0.02, pairs_per_epoch: int = 1024) -> dict:
    """Repeat query-disjoint holdouts with different seeded query partitions."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    hits_by_query = query_hits_scores(candidates, hits_edges) if hits_edges is not None else None
    runs = [run(candidates, test_fraction, seed + index, epochs, hits_by_query, ablations,
                learning_rate=learning_rate, l2=l2, pairs_per_epoch=pairs_per_epoch)
            for index in range(repeats)]
    names = sorted(runs[0]["test_evaluation"]["macro_ndcg_at_k"])
    summary = {}
    for name in names:
        values = [item["test_evaluation"]["macro_ndcg_at_k"][name] for item in runs]
        summary[name] = {"mean": sum(values) / len(values), "min": min(values), "max": max(values)}
    if ablations:
        summary["adaptive_signal_ablations"] = {}
        for signal_name in SIGNALS:
            ndcg_values = [item["adaptive_signal_ablations"][signal_name]["macro_ndcg_at_10"]
                           for item in runs]
            delta_values = [item["adaptive_signal_ablations"][signal_name]["full_minus_ablated_delta"]
                            for item in runs]
            summary["adaptive_signal_ablations"][signal_name] = {
                "macro_ndcg_at_10_mean": sum(ndcg_values) / len(ndcg_values),
                "full_minus_ablated_delta_mean": sum(delta_values) / len(delta_values),
            }
    return {"protocol": "repeated query-disjoint holdouts; query overlap across repeat test sets is possible",
            "repeats": repeats, "aggregate_test_ndcg_at_10": summary, "runs": runs}


def run_kfold(candidates: Sequence[Candidate], folds: int = 5, seed: int = 7, epochs: int = 350,
              hits_edges: Sequence[tuple[str, str]] | None = None, ablations: bool = False,
              bootstrap_samples: int = 4000, learning_rate: float = 1.0,
              l2: float = 0.02, pairs_per_epoch: int = 1024) -> dict:
    """Evaluate each query once in seeded, query-disjoint k-fold cross-validation."""
    query_ids = sorted(_group(candidates))
    if folds < 2 or folds > len(query_ids):
        raise ValueError("folds must be between 2 and the number of distinct queries")
    random.Random(seed).shuffle(query_ids)
    test_sets = [set(query_ids[index::folds]) for index in range(folds)]
    hits_by_query = query_hits_scores(candidates, hits_edges) if hits_edges is not None else None
    runs = [run(candidates, seed=seed + index, epochs=epochs, hits_by_query=hits_by_query,
                ablations=ablations, test_query_ids=test_ids, learning_rate=learning_rate,
                l2=l2, pairs_per_epoch=pairs_per_epoch)
            for index, test_ids in enumerate(test_sets)]

    per_query: dict[str, dict[str, float]] = {}
    ablation_per_query: dict[str, dict[str, float]] = {name: {} for name in SIGNALS}
    fold_sizes = []
    for item in runs:
        fold_scores = item["test_evaluation"]["per_query_ndcg"]
        fold_sizes.append(len(fold_scores))
        for query_id, scores in fold_scores.items():
            if query_id in per_query:
                raise ValueError(f"query appeared in multiple test folds: {query_id}")
            per_query[query_id] = scores
        if ablations:
            for signal_name in SIGNALS:
                for query_id, score in item["adaptive_signal_ablations"][signal_name]["per_query_ndcg"].items():
                    if query_id in ablation_per_query[signal_name]:
                        raise ValueError(f"query appeared in multiple ablation test folds: {query_id}")
                    ablation_per_query[signal_name][query_id] = score

    names = sorted(next(iter(per_query.values())))
    means = {name: sum(scores[name] for scores in per_query.values()) / len(per_query) for name in names}
    rng = random.Random(seed + 191)
    intervals = {}
    for baseline in names:
        if baseline == "acpr_adaptive":
            continue
        deltas = [scores["acpr_adaptive"] - scores[baseline] for scores in per_query.values()]
        samples = sorted(sum(deltas[rng.randrange(len(deltas))] for _ in deltas) / len(deltas)
                         for _ in range(bootstrap_samples))
        intervals[baseline] = {
            "mean_delta": sum(deltas) / len(deltas),
            "ci95_low": samples[int(0.025 * (bootstrap_samples - 1))],
            "ci95_high": samples[int(0.975 * (bootstrap_samples - 1))],
        }
    result = {
        "protocol": "seeded query-disjoint k-fold cross-validation; each query appears in exactly one test fold",
        "folds": folds,
        "seed": seed,
        "fold_test_query_counts": fold_sizes,
        "queries": len(per_query),
        "aggregate_test_ndcg_at_10": means,
        "paired_query_bootstrap_acpr_delta_ci95": intervals,
        "runs": runs,
    }
    if ablations:
        result["adaptive_signal_ablations"] = {}
        for signal_name, score_by_query in ablation_per_query.items():
            deltas = [per_query[qid]["acpr_adaptive"] - score_by_query[qid] for qid in per_query]
            rng = random.Random(seed + 311 + SIGNALS.index(signal_name))
            samples = sorted(sum(deltas[rng.randrange(len(deltas))] for _ in deltas) / len(deltas)
                             for _ in range(bootstrap_samples))
            result["adaptive_signal_ablations"][signal_name] = {
                "macro_ndcg_at_10": sum(score_by_query.values()) / len(score_by_query),
                "full_minus_ablated_delta": sum(deltas) / len(deltas),
                "paired_query_bootstrap_delta_ci95": [
                    samples[int(0.025 * (bootstrap_samples - 1))],
                    samples[int(0.975 * (bootstrap_samples - 1))],
                ],
                "queries": len(score_by_query),
                "bootstrap_samples": bootstrap_samples,
            }
    return result


def main():
    parser = argparse.ArgumentParser(description="Train/evaluate ACPR on a CSV of judged query-document candidates.")
    parser.add_argument("csv", nargs="?", type=Path, help="CSV with columns documented in README.md")
    parser.add_argument("--edges", type=Path, help="optional edge-list CSV with source,target columns for HITS")
    parser.add_argument("--demo", action="store_true", help="run a generated toy sanity check; not a research result")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--epochs", type=int, default=350)
    parser.add_argument("--learning-rate", type=float, default=1.0)
    parser.add_argument("--l2", type=float, default=0.02)
    parser.add_argument("--pairs-per-epoch", type=int, default=1024)
    parser.add_argument("--repeats", type=int, default=1,
                        help="number of seeded query-disjoint holdouts (default: 1)")
    parser.add_argument("--folds", type=int,
                        help="use query-disjoint k-fold cross-validation; each query is tested once")
    parser.add_argument("--output", type=Path,
                        help="optional path to save the JSON result and input/code hashes")
    parser.add_argument("--ablations", action="store_true",
                        help="train four extra models, removing one signal at a time")
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("--epochs must be at least 1")
    if args.learning_rate <= 0:
        parser.error("--learning-rate must be positive")
    if args.l2 < 0:
        parser.error("--l2 must be nonnegative")
    if args.pairs_per_epoch < 1:
        parser.error("--pairs-per-epoch must be at least 1")
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.folds is not None and args.folds < 2:
        parser.error("--folds must be at least 2")
    if args.demo:
        data = synthetic_demo()
        if args.folds is not None:
            result = run_kfold(data, folds=args.folds, seed=args.seed, epochs=args.epochs,
                               ablations=args.ablations, learning_rate=args.learning_rate,
                               l2=args.l2, pairs_per_epoch=args.pairs_per_epoch)
        else:
            result = run_repeated(data, repeats=args.repeats, seed=args.seed, epochs=args.epochs,
                                  ablations=args.ablations, learning_rate=args.learning_rate,
                                  l2=args.l2, pairs_per_epoch=args.pairs_per_epoch)
        result["status"] = "synthetic sanity check only; no efficacy claim"
        data_source = {"kind": "generated synthetic sanity data", "generator_seed": 43}
    elif args.csv:
        data = _read_rows(args.csv)
        hits_edges = None
        if args.edges:
            with args.edges.open("r", newline="", encoding="utf-8") as handle:
                edge_reader = csv.DictReader(handle)
                hits_edges = [(row["source"], row["target"]) for row in edge_reader]
        if args.folds is not None:
            result = run_kfold(data, folds=args.folds, seed=args.seed, epochs=args.epochs,
                               hits_edges=hits_edges, ablations=args.ablations,
                               learning_rate=args.learning_rate, l2=args.l2,
                               pairs_per_epoch=args.pairs_per_epoch)
        else:
            result = run_repeated(data, repeats=args.repeats, seed=args.seed, epochs=args.epochs,
                                  hits_edges=hits_edges, ablations=args.ablations,
                                  learning_rate=args.learning_rate, l2=args.l2,
                                  pairs_per_epoch=args.pairs_per_epoch)
        data_source = {"kind": "user-provided CSV", "sha256": sha256_file(args.csv)}
        if args.edges:
            data_source["edges_sha256"] = sha256_file(args.edges)
    else:
        parser.error("provide a judged CSV or use --demo")
    result["reproducibility"] = {
        "python_version": platform.python_version(),
        "code_sha256": sha256_file(Path(__file__)),
        "seed": args.seed,
        "epochs": args.epochs,
        "learning_rate": args.learning_rate,
        "l2_regularization": args.l2,
        "pairs_per_epoch": args.pairs_per_epoch,
        "ndcg_k": 10,
        "bootstrap_samples": 4000,
        "repeats": args.repeats,
        "folds": args.folds,
        "ablations": args.ablations,
        "test_fraction": 0.25 if args.folds is None else None,
        "data_source": data_source,
    }
    serialized = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()
