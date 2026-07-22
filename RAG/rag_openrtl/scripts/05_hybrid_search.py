import argparse
import sqlite3
from collections import defaultdict
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer


def fts_search(conn: sqlite3.Connection, query: str, limit: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            m.sample_index,
            m.module_name,
            m.lic_name,
            m.repo_url,
            snippet(modules_fts, 4, '[', ']', ' ... ', 28) AS snippet
        FROM modules_fts
        JOIN modules m ON m.sample_index = modules_fts.sample_index
        WHERE modules_fts MATCH ?
        ORDER BY rank
        LIMIT ?;
        """,
        (query, limit),
    ).fetchall()
    return [dict(row) | {"source": "fts"} for row in rows]


def vector_search(
    persist_dir: str,
    collection_name: str,
    model_name: str,
    query: str,
    limit: int,
) -> list[dict]:
    client = chromadb.PersistentClient(path=persist_dir)
    collection = client.get_collection(collection_name)
    model = SentenceTransformer(model_name)
    embedding = model.encode([query], normalize_embeddings=True).tolist()[0]
    result = collection.query(query_embeddings=[embedding], n_results=limit)

    rows: list[dict] = []
    ids = result.get("ids", [[]])[0]
    docs = result.get("documents", [[]])[0]
    metas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    for item_id, doc, meta, distance in zip(ids, docs, metas, distances):
        rows.append(
            {
                "sample_index": meta.get("sample_index"),
                "module_name": meta.get("module_name", ""),
                "lic_name": meta.get("lic_name", ""),
                "repo_url": meta.get("repo_url", ""),
                "channel": meta.get("channel", ""),
                "vector_id": item_id,
                "distance": distance,
                "snippet": (doc or "").replace("\n", " ")[:500],
                "source": "vector",
            }
        )
    return rows


def rrf_merge(fts_rows: list[dict], vector_rows: list[dict], limit: int, k: int = 60) -> list[dict]:
    scores: dict[int, float] = defaultdict(float)
    records: dict[int, dict] = {}

    for rank, row in enumerate(fts_rows, start=1):
        idx = int(row["sample_index"])
        scores[idx] += 1.0 / (k + rank)
        records.setdefault(idx, row | {"sources": []})
        records[idx]["sources"].append("fts")

    for rank, row in enumerate(vector_rows, start=1):
        idx = int(row["sample_index"])
        scores[idx] += 1.0 / (k + rank)
        records.setdefault(idx, row | {"sources": []})
        records[idx]["sources"].append("vector")

    merged = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
    return [records[idx] | {"score": score} for idx, score in merged]


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid search over SQLite FTS and Chroma vectors.")
    parser.add_argument("--db", default="db/openrtlset.sqlite")
    parser.add_argument("--persist-dir", default="vectors/chroma")
    parser.add_argument("--collection", default="openrtlset_modules")
    parser.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2")
    parser.add_argument("--query", required=True)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--candidates", type=int, default=20)
    args = parser.parse_args()

    if not Path(args.persist_dir).exists():
        raise FileNotFoundError(f"Vector index not found: {args.persist_dir}")

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    fts_rows = fts_search(conn, args.query, args.candidates)
    conn.close()

    vector_rows = vector_search(
        args.persist_dir,
        args.collection,
        args.model,
        args.query,
        args.candidates,
    )

    rows = rrf_merge(fts_rows, vector_rows, args.limit)
    for i, row in enumerate(rows, start=1):
        sources = ",".join(row.get("sources", [row.get("source", "")]))
        print(f"\n[{i}] score={row['score']:.4f} sources={sources} index={row['sample_index']} module={row['module_name']}")
        print(f"license={row['lic_name']}")
        print(f"repo={row['repo_url']}")
        print(row["snippet"][:800])


if __name__ == "__main__":
    main()

