"""Build license-filtered ACPR features from the TREC-COVID Round 5 snapshot.

This is a text/data-mining adapter. It never writes article text into outputs.
Use only after reviewing the CORD-19 dataset agreement and source-item licenses.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import tarfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from acpr import freshness_score, page_rank

SNAPSHOT_DATE = date(2020, 7, 16)
ALLOWED_LICENSES = {"cc0", "cc-by"}
TOKEN_RE = re.compile(r"[a-z0-9]+")
LINK_CUES = re.compile(
    r"\b(review|reviews|systematic|meta.analysis|overview|survey|guideline|evidence|studies|"
    r"sources|origin|evolution|mechanism|outcomes)\b", re.I
)
FRESH_CUES = re.compile(
    r"\b(recent|latest|current|new|emerging|progress|change|changes|updated|future|long.term|"
    r"during|re.opening|mutation|mutations|how.long|survive)\b", re.I
)
TRUST_CUES = re.compile(
    r"\b(clinical|guideline|best.practice|risk|safety|treatment|drug|therapy|test|diagnos|"
    r"mortality|trial|effective|evidence)\b", re.I
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_doi(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value)
    value = re.sub(r"^doi:\s*", "", value)
    return value.strip().rstrip(".,;)")


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def read_qrels(path: Path) -> tuple[dict[str, dict[str, int]], int]:
    qrels: dict[str, dict[str, int]] = defaultdict(dict)
    skipped_unjudged = 0
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 4:
            raise ValueError(f"invalid qrels row at line {line_no}")
        query_id, _iteration, doc_id, raw_grade = parts
        grade = int(raw_grade)
        if grade == -1:
            skipped_unjudged += 1
            continue
        if grade < 0:
            raise ValueError(f"unexpected negative relevance at line {line_no}: {grade}")
        if doc_id in qrels[query_id]:
            raise ValueError(f"duplicate query/document judgment at line {line_no}")
        qrels[query_id][doc_id] = grade
    return dict(qrels), skipped_unjudged


def read_topics(path: Path) -> dict[str, dict[str, str]]:
    root = ET.parse(path).getroot()
    topics = {}
    for item in root.findall("topic"):
        query_id = item.attrib["number"]
        topics[query_id] = {
            "query": (item.findtext("query") or "").strip(),
            "question": (item.findtext("question") or "").strip(),
            "narrative": (item.findtext("narrative") or "").strip(),
        }
    if not topics:
        raise ValueError("topic XML contains no <topic> records")
    return topics


def read_metadata(path: Path):
    docs: dict[str, dict] = {}
    doi_to_doc: dict[str, str] = {}
    title_to_doc: dict[str, str] = {}
    parse_path_to_doc: dict[str, str] = {}
    parse_basename_to_doc: dict[str, str] = {}
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"cord_uid", "license", "title", "abstract", "publish_time", "doi", "sha",
                    "pdf_json_files", "pmc_json_files"}
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"metadata missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            licenses = {part.strip().lower() for part in (row["license"] or "").split(";") if part.strip()}
            if not licenses & ALLOWED_LICENSES:
                continue
            doc_id = row["cord_uid"].strip()
            if not doc_id:
                continue
            current = docs.get(doc_id)
            candidate = {
                "licenses": licenses,
                "title": (row["title"] or "").strip(),
                "abstract": (row["abstract"] or "").strip(),
                "publish_time": (row["publish_time"] or "").strip(),
                "dois": set(),
                "paths": set(),
            }
            if current:
                current["licenses"].update(candidate["licenses"])
                for field in ("title", "abstract", "publish_time"):
                    if len(candidate[field]) > len(current[field]):
                        current[field] = candidate[field]
                current["dois"].update(candidate["dois"])
                current["paths"].update(candidate["paths"])
            else:
                docs[doc_id] = candidate
                current = candidate
            for raw_doi in (row["doi"] or "").split(";"):
                doi = normalize_doi(raw_doi)
                if doi:
                    current["dois"].add(doi)
                    doi_to_doc.setdefault(doi, doc_id)
            for column in ("pdf_json_files", "pmc_json_files"):
                for raw_path in (row[column] or "").split(";"):
                    rel = raw_path.strip().replace("\\", "/").lstrip("./")
                    if rel:
                        current["paths"].add(rel)
                        parse_path_to_doc.setdefault(rel, doc_id)
                        parse_basename_to_doc.setdefault(Path(rel).name, doc_id)
            for raw_sha in (row["sha"] or "").split(";"):
                sha = raw_sha.strip().lower()
                if sha:
                    parse_basename_to_doc.setdefault(f"{sha}.json", doc_id)
    title_candidates: dict[str, list[str]] = defaultdict(list)
    for doc_id, info in docs.items():
        normalized_title = " ".join(tokenize(info["title"]))
        if normalized_title:
            title_candidates[normalized_title].append(doc_id)
    title_to_doc = {title: ids[0] for title, ids in title_candidates.items() if len(ids) == 1}
    return docs, doi_to_doc, title_to_doc, parse_path_to_doc, parse_basename_to_doc


def extract_citation_edges(archive: Path, docs: dict[str, dict], doi_to_doc: dict[str, str],
                           title_to_doc: dict[str, str], parse_path_to_doc: dict[str, str],
                           parse_basename_to_doc: dict[str, str]) -> tuple[set[tuple[str, str]], dict]:
    eligible = set(docs)
    edges: set[tuple[str, str]] = set()
    stats = Counter()
    parsed_source_docs = set()
    with tarfile.open(archive, mode="r:gz") as bundle:
        for member in bundle:
            if not member.isfile() or not member.name.lower().endswith(".json"):
                continue
            name = member.name.replace("\\", "/").lstrip("./")
            doc_id = parse_path_to_doc.get(name) or parse_basename_to_doc.get(Path(name).name)
            if doc_id not in eligible:
                continue
            stream = bundle.extractfile(member)
            if stream is None:
                continue
            stats["eligible_parse_files_seen"] += 1
            parsed_source_docs.add(doc_id)
            try:
                parsed = json.load(stream)
            except (json.JSONDecodeError, UnicodeDecodeError):
                stats["malformed_parse_files"] += 1
                continue
            refs = parsed.get("bib_entries", {})
            for entry in refs.values() if isinstance(refs, dict) else ():
                stats["bibliography_entries"] += 1
                target = None
                other_ids = entry.get("other_ids", {}) if isinstance(entry, dict) else {}
                dois = other_ids.get("DOI", []) if isinstance(other_ids, dict) else []
                if isinstance(dois, str):
                    dois = [dois]
                for raw_doi in dois:
                    target = doi_to_doc.get(normalize_doi(str(raw_doi)))
                    if target:
                        stats["doi_matched_references"] += 1
                        break
                if target is None and isinstance(entry, dict):
                    title = " ".join(tokenize(str(entry.get("title", ""))))
                    if title:
                        target = title_to_doc.get(title)
                        if target:
                            stats["title_matched_references"] += 1
                if target in eligible and target != doc_id:
                    edges.add((doc_id, target))
                else:
                    stats["unmatched_references"] += 1
    stats["unique_edges"] = len(edges)
    stats["eligible_source_documents_with_parse"] = len(parsed_source_docs)
    stats["eligible_documents_with_parse_path"] = sum(bool(info["paths"]) for info in docs.values())
    stats["eligible_documents_without_parse_path"] = len(docs) - stats["eligible_documents_with_parse_path"]
    return edges, dict(stats)


def bm25_scores(docs: dict[str, dict], topics: dict[str, dict[str, str]], qrels: dict[str, dict[str, int]]):
    eligible_text = {}
    document_frequencies = Counter()
    total_length = 0
    for doc_id, info in docs.items():
        terms = tokenize(info["title"] + " " + info["abstract"])
        if not terms:
            continue
        frequencies = Counter(terms)
        eligible_text[doc_id] = (frequencies, len(terms))
        document_frequencies.update(frequencies.keys())
        total_length += len(terms)
    count = len(eligible_text)
    average_length = total_length / max(count, 1)
    k1, b = 1.2, 0.75
    results = {}
    for query_id, judgments in qrels.items():
        terms = Counter(tokenize(topics[query_id]["query"]))
        query_scores = {}
        for doc_id in judgments:
            item = eligible_text.get(doc_id)
            if item is None:
                query_scores[doc_id] = 0.0
                continue
            frequencies, length = item
            score = 0.0
            for term, qtf in terms.items():
                tf = frequencies.get(term, 0)
                if not tf:
                    continue
                df = document_frequencies[term]
                idf = math.log1p((count - df + 0.5) / (df + 0.5))
                norm = tf + k1 * (1.0 - b + b * length / max(average_length, 1e-12))
                score += qtf * idf * tf * (k1 + 1.0) / norm
            query_scores[doc_id] = score
        results[query_id] = query_scores
    return results, {"bm25_corpus_documents": count, "bm25_average_document_length": average_length,
                     "bm25_k1": k1, "bm25_b": b, "bm25_query_field": "topic query only"}


def query_context(topic: dict[str, str]) -> tuple[float, float, float, float]:
    text = " ".join(topic.values())
    query_tokens = set(tokenize(topic["query"] + " " + topic["question"]))
    specificity = min(1.0, len(query_tokens) / 12.0)
    return (
        min(1.0, len(LINK_CUES.findall(text)) / 2.0),
        specificity,
        min(1.0, len(FRESH_CUES.findall(text)) / 2.0),
        min(1.0, len(TRUST_CUES.findall(text)) / 2.0),
    )


def prepare(metadata_path: Path, topics_path: Path, qrels_path: Path, archive_path: Path,
            output_csv: Path, edges_csv: Path, manifest_path: Path, half_life_days: float = 180.0):
    topics = read_topics(topics_path)
    raw_qrels, skipped_unjudged = read_qrels(qrels_path)
    docs, doi_to_doc, title_to_doc, path_to_doc, basename_to_doc = read_metadata(metadata_path)
    filtered_qrels = {
        query_id: {doc_id: grade for doc_id, grade in judgments.items() if doc_id in docs}
        for query_id, judgments in raw_qrels.items()
    }
    filtered_qrels = {qid: values for qid, values in filtered_qrels.items() if values}
    if set(filtered_qrels) != set(topics):
        raise ValueError("every topic must retain at least one license-eligible judged document")
    eligible_relevant = sum(grade > 0 for q in filtered_qrels.values() for grade in q.values())
    if any(not any(grade > 0 for grade in judgments.values()) for judgments in filtered_qrels.values()):
        raise ValueError("at least one topic has no relevant documents after license filtering")

    edges, graph_stats = extract_citation_edges(archive_path, docs, doi_to_doc, title_to_doc,
                                                path_to_doc, basename_to_doc)
    pagerank = page_rank(docs.keys(), edges)
    edge_by_query = []
    for source, target in sorted(edges):
        edge_by_query.append((source, target))

    text_scores, bm25_stats = bm25_scores(docs, topics, filtered_qrels)
    rows = []
    future_dates = 0
    missing_dates = 0
    missing_abstract_docs = set()
    for query_id, judgments in filtered_qrels.items():
        topic = topics[query_id]
        context = query_context(topic)
        for doc_id, relevance in judgments.items():
            info = docs[doc_id]
            if not info["abstract"]:
                missing_abstract_docs.add(doc_id)
            published = None
            try:
                published = date.fromisoformat(info["publish_time"][:10])
            except (ValueError, TypeError):
                missing_dates += 1
            if published is None:
                freshness = 0.0
            else:
                age_days = (SNAPSHOT_DATE - published).days
                if age_days < 0:
                    future_dates += 1
                    age_days = 0
                freshness = freshness_score(age_days, half_life_days)
            rows.append({
                "query_id": query_id,
                "doc_id": doc_id,
                "relevance": relevance,
                "link": pagerank.get(doc_id, 0.0),
                "semantic": text_scores[query_id].get(doc_id, 0.0),
                "freshness": freshness,
                "trust": 0.0,
                "need_link": context[0],
                "need_semantic": context[1],
                "need_freshness": context[2],
                "need_trust": context[3],
            })

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["query_id", "doc_id", "relevance", "link", "semantic",
                                                    "freshness", "trust", "need_link", "need_semantic",
                                                    "need_freshness", "need_trust"])
        writer.writeheader()
        writer.writerows(rows)
    edges_csv.parent.mkdir(parents=True, exist_ok=True)
    with edges_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["source", "target"])
        writer.writerows(edge_by_query)

    manifest = {
        "dataset": "TREC-COVID Round 5 / CORD-19 2020-07-16",
        "purpose": "local text/data-mining research; no article text is included in outputs",
        "license_filter": sorted(ALLOWED_LICENSES),
        "excluded_qrel_grade_minus_one_count": skipped_unjudged,
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "freshness_half_life_days": half_life_days,
        "trust_signal": "unavailable; set to zero; this is a partial three-signal study",
        "query_context": {
            "need_link": "clipped cue count in query, question, and narrative",
            "need_semantic": "unique token count in query and question, divided by 12 and clipped",
            "need_freshness": "clipped cue count in query, question, and narrative",
            "need_trust": "clipped clinical/reliability cue count; trust document signal is unavailable and set to zero",
            "cue_lexicons": {"link": LINK_CUES.pattern, "freshness": FRESH_CUES.pattern,
                             "trust": TRUST_CUES.pattern},
        },
        "qrels": {
            "topics": len(filtered_qrels),
            "candidate_rows": len(rows),
            "unique_candidate_documents": len({r["doc_id"] for r in rows}),
            "positive_judgments": eligible_relevant,
        },
        "features": {
            "link": "PageRank over the directed citation graph induced by all eligible CORD-19 papers",
            "semantic": "BM25 over title and abstract, query field only",
            "freshness": "exponential decay as of the Round 5 snapshot date",
            **bm25_stats,
            **graph_stats,
            "future_publication_dates_clamped_to_snapshot": future_dates,
            "missing_publication_dates": missing_dates,
            "candidate_documents_missing_abstract": len(missing_abstract_docs),
        },
        "files": {
            "preprocessor_sha256": sha256_file(Path(__file__)),
            "metadata_sha256": sha256_file(metadata_path),
            "topics_sha256": sha256_file(topics_path),
            "qrels_sha256": sha256_file(qrels_path),
            "citation_archive_sha256": sha256_file(archive_path),
            "candidate_csv_sha256": sha256_file(output_csv),
            "edges_csv_sha256": sha256_file(edges_csv),
        },
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--topics", type=Path, required=True)
    parser.add_argument("--qrels", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True, help="CORD-19 document_parses.tar.gz")
    parser.add_argument("--output", type=Path, required=True, help="candidate feature CSV")
    parser.add_argument("--edges", type=Path, required=True, help="extracted eligible citation edge CSV")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--half-life-days", type=float, default=180.0)
    args = parser.parse_args()
    if args.half_life_days <= 0:
        parser.error("--half-life-days must be positive")
    manifest = prepare(args.metadata, args.topics, args.qrels, args.archive,
                       args.output, args.edges, args.manifest, args.half_life_days)
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
