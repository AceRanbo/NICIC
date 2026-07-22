import argparse
import sqlite3


def has_fts(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='modules_fts';"
    ).fetchone()
    return row is not None


def query_fts(conn: sqlite3.Connection, query: str, limit: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT
            m.sample_index,
            m.module_name,
            m.lic_name,
            m.repo_url,
            snippet(modules_fts, 4, '[', ']', ' ... ', 20) AS snippet
        FROM modules_fts
        JOIN modules m ON m.sample_index = modules_fts.sample_index
        WHERE modules_fts MATCH ?
        ORDER BY rank
        LIMIT ?;
        """,
        (query, limit),
    ).fetchall()


def query_like(conn: sqlite3.Connection, query: str, limit: int) -> list[sqlite3.Row]:
    pattern = f"%{query}%"
    return conn.execute(
        """
        SELECT
            sample_index,
            module_name,
            lic_name,
            repo_url,
            substr(llm_response, 1, 400) AS snippet
        FROM modules
        WHERE module_name LIKE ?
           OR llm_response LIKE ?
           OR full_code LIKE ?
        LIMIT ?;
        """,
        (pattern, pattern, pattern, limit),
    ).fetchall()


def main() -> None:
    parser = argparse.ArgumentParser(description="Query the OpenRTLSet SQLite database.")
    parser.add_argument("--db", default="db/openrtlset.sqlite", help="SQLite database path.")
    parser.add_argument("--query", required=True, help="FTS or fallback LIKE query.")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    rows = query_fts(conn, args.query, args.limit) if has_fts(conn) else query_like(conn, args.query, args.limit)
    for i, row in enumerate(rows, start=1):
        print(f"\n[{i}] index={row['sample_index']} module={row['module_name']} license={row['lic_name']}")
        print(f"repo={row['repo_url']}")
        print(row["snippet"].replace("\n", " ")[:800])

    conn.close()


if __name__ == "__main__":
    main()

