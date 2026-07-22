import argparse
import json
import re
import sqlite3
from pathlib import Path

from datasets import load_from_disk
from tqdm import tqdm


MODULE_RE = re.compile(r"\bmodule\s+([A-Za-z_][A-Za-z0-9_$]*)")


def infer_module_name(ioheader: str, full_code: str) -> str:
    for text in (ioheader or "", full_code or ""):
        match = MODULE_RE.search(text)
        if match:
            return match.group(1)
    return ""


def create_schema(conn: sqlite3.Connection) -> bool:
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = NORMAL;

        CREATE TABLE IF NOT EXISTS modules (
            sample_index INTEGER PRIMARY KEY,
            module_name TEXT,
            ioheader TEXT,
            verilog_code TEXT,
            full_code TEXT,
            llm_response TEXT,
            repo_url TEXT,
            lic_name TEXT,
            children_index_json TEXT,
            code_len INTEGER NOT NULL,
            desc_len INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_modules_module_name ON modules(module_name);
        CREATE INDEX IF NOT EXISTS idx_modules_license ON modules(lic_name);
        CREATE INDEX IF NOT EXISTS idx_modules_repo_url ON modules(repo_url);
        """
    )

    try:
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS modules_fts USING fts5(
                sample_index UNINDEXED,
                module_name,
                ioheader,
                full_code,
                llm_response,
                repo_url,
                lic_name
            );
            """
        )
        return True
    except sqlite3.OperationalError as exc:
        print(f"FTS5 unavailable; continuing without full-text index: {exc}")
        return False


def row_to_record(row: dict) -> tuple:
    ioheader = row.get("ioheader") or ""
    full_code = row.get("full_code") or ""
    verilog_code = row.get("verilog_code") or ""
    llm_response = row.get("llm_response") or ""
    module_name = infer_module_name(ioheader, full_code)
    children = row.get("children_index") or []

    return (
        int(row["index"]),
        module_name,
        ioheader,
        verilog_code,
        full_code,
        llm_response,
        row.get("Repo_url") or "",
        row.get("lic_name") or "",
        json.dumps(children, ensure_ascii=False),
        len(full_code),
        len(llm_response),
    )


def insert_batch(conn: sqlite3.Connection, records: list[tuple], use_fts: bool) -> None:
    conn.executemany(
        """
        INSERT OR REPLACE INTO modules (
            sample_index, module_name, ioheader, verilog_code, full_code,
            llm_response, repo_url, lic_name, children_index_json, code_len, desc_len
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        records,
    )

    if use_fts:
        conn.executemany(
            """
            INSERT INTO modules_fts (
                sample_index, module_name, ioheader, full_code, llm_response, repo_url, lic_name
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            [
                (r[0], r[1], r[2], r[4], r[5], r[6], r[7])
                for r in records
            ],
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a SQLite database from local OpenRTLSet data.")
    parser.add_argument("--dataset", default=r"C:\OpenRTLSet\dataset", help="Path to local dataset directory.")
    parser.add_argument("--db", default="db/openrtlset.sqlite", help="SQLite output path.")
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    ds = load_from_disk(str(dataset_path))
    conn = sqlite3.connect(str(db_path))
    use_fts = create_schema(conn)

    if use_fts:
        conn.execute("DELETE FROM modules_fts;")
    conn.execute("DELETE FROM modules;")
    conn.commit()

    batch: list[tuple] = []
    for row in tqdm(ds, total=len(ds), desc="Indexing OpenRTLSet"):
        batch.append(row_to_record(row))
        if len(batch) >= args.batch_size:
            insert_batch(conn, batch, use_fts)
            conn.commit()
            batch.clear()

    if batch:
        insert_batch(conn, batch, use_fts)
        conn.commit()

    stats = conn.execute(
        """
        SELECT
            COUNT(*) AS rows,
            COUNT(DISTINCT module_name) AS distinct_modules,
            ROUND(AVG(code_len), 1) AS avg_code_len,
            ROUND(AVG(desc_len), 1) AS avg_desc_len
        FROM modules;
        """
    ).fetchone()
    conn.close()

    print(json.dumps({
        "db": str(db_path),
        "rows": stats[0],
        "distinct_modules": stats[1],
        "avg_code_len": stats[2],
        "avg_desc_len": stats[3],
        "fts5": use_fts,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

