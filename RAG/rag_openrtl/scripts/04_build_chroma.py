import argparse
import sqlite3
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer
from tqdm import tqdm


def fetch_rows(conn: sqlite3.Connection, limit: int | None) -> list[sqlite3.Row]:
    sql = """
        SELECT
            sample_index,
            module_name,
            ioheader,
            full_code,
            llm_response,
            repo_url,
            lic_name,
            code_len,
            desc_len
        FROM modules
        ORDER BY sample_index
    """
    if limit:
        sql += " LIMIT ?"
        return conn.execute(sql, (limit,)).fetchall()
    return conn.execute(sql).fetchall()


def make_documents(row: sqlite3.Row, channel: str, max_code_chars: int) -> list[tuple[str, str, dict]]:
    docs: list[tuple[str, str, dict]] = []
    base_meta = {
        "sample_index": int(row["sample_index"]),
        "module_name": row["module_name"] or "",
        "repo_url": row["repo_url"] or "",
        "lic_name": row["lic_name"] or "",
    }

    if channel in ("description", "both") and row["llm_response"]:
        text = f"Module: {row['module_name']}\nDescription:\n{row['llm_response']}"
        docs.append((f"desc-{row['sample_index']}", text, {**base_meta, "channel": "description"}))

    if channel in ("code", "both") and row["full_code"]:
        code = row["full_code"] or ""
        if max_code_chars > 0:
            code = code[:max_code_chars]
        text = (
            f"Module: {row['module_name']}\n"
            f"I/O:\n{row['ioheader'] or ''}\n"
            f"Code:\n{code}"
        )
        docs.append((
            f"code-{row['sample_index']}",
            text,
            {**base_meta, "channel": "code", "max_code_chars": max_code_chars},
        ))

    return docs


def chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a Chroma vector index from the OpenRTLSet SQLite database.")
    parser.add_argument("--db", default="db/openrtlset.sqlite", help="SQLite database path.")
    parser.add_argument("--persist-dir", default="vectors/chroma", help="Chroma persistence directory.")
    parser.add_argument("--collection", default="openrtlset_modules", help="Chroma collection name.")
    parser.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2", help="SentenceTransformer model.")
    parser.add_argument("--channel", choices=["description", "code", "both"], default="description")
    parser.add_argument("--limit", type=int, default=5000, help="Limit rows for MVP indexing. Use 0 for all rows.")
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--max-code-chars", type=int, default=4000, help="Truncate full_code to this many chars for code-channel embeddings. Use 0 for no truncation.")
    parser.add_argument("--reset", action="store_true", help="Delete and rebuild the target collection.")
    args = parser.parse_args()

    limit = None if args.limit == 0 else args.limit
    persist_dir = Path(args.persist_dir)
    persist_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = fetch_rows(conn, limit)
    conn.close()

    docs: list[tuple[str, str, dict]] = []
    for row in rows:
        docs.extend(make_documents(row, args.channel, args.max_code_chars))

    client = chromadb.PersistentClient(path=str(persist_dir))
    if args.reset:
        try:
            client.delete_collection(args.collection)
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=args.collection,
        metadata={
            "source": "OpenRTLSet",
            "embedding_model": args.model,
            "channel": args.channel,
            "max_code_chars": args.max_code_chars,
        },
    )

    model = SentenceTransformer(args.model)

    total_added = 0
    for batch in tqdm(list(chunks(docs, args.batch_size)), desc="Embedding OpenRTLSet"):
        ids = [item[0] for item in batch]
        texts = [item[1] for item in batch]
        metadatas = [item[2] for item in batch]
        embeddings = model.encode(
            texts,
            batch_size=args.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        collection.upsert(
            ids=ids,
            documents=texts,
            metadatas=metadatas,
            embeddings=embeddings.tolist(),
        )
        total_added += len(batch)

    print({
        "persist_dir": str(persist_dir),
        "collection": args.collection,
        "model": args.model,
        "channel": args.channel,
        "source_rows": len(rows),
        "vectors_upserted": total_added,
        "collection_count": collection.count(),
    })


if __name__ == "__main__":
    main()

