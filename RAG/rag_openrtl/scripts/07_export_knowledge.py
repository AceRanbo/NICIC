"""Export OpenRTLSet database to knowledge documents for 鏂囧績蹇爜."""
import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any


def connect_db(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_modules(conn: sqlite3.Connection, limit: int | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT
            sample_index,
            module_name,
            ioheader,
            verilog_code,
            full_code,
            llm_response,
            repo_url,
            lic_name,
            code_len,
            desc_len
        FROM modules
        WHERE module_name IS NOT NULL AND module_name != ''
        ORDER BY sample_index
    """
    if limit:
        sql += f" LIMIT {limit}"
    rows = conn.execute(sql).fetchall()
    return [dict(row) for row in rows]


def format_module_doc(m: dict[str, Any]) -> str:
    """Format a single module as markdown document."""
    lines = [
        f"# Module: {m['module_name']}",
        "",
        f"**Sample Index:** {m['sample_index']}",
        f"**License:** {m.get('lic_name', 'Unknown')}",
        f"**Repository:** {m.get('repo_url', 'N/A')}",
        "",
        "## Description",
        "",
        m.get('llm_response', 'No description available.'),
        "",
        "## Interface",
        "",
        "```verilog",
        m.get('ioheader', '// No interface header available'),
        "```",
        "",
    ]

    # Only include full code if it's not too large
    code = m.get('full_code', '')
    if code and len(code) < 5000:
        lines.extend([
            "## Implementation",
            "",
            "```verilog",
            code,
            "```",
            "",
        ])
    elif code:
        lines.extend([
            "## Implementation",
            "",
            f"*Code too long ({len(code)} chars). See repository for full implementation.*",
            "",
        ])

    lines.append("---\n")
    return "\n".join(lines)


def export_by_category(conn: sqlite3.Connection, output_dir: Path, modules_per_file: int = 100) -> None:
    """Export modules grouped into category files."""
    output_dir.mkdir(parents=True, exist_ok=True)

    # Get license distribution
    licenses = conn.execute(
        "SELECT lic_name, COUNT(*) as cnt FROM modules WHERE lic_name IS NOT NULL GROUP BY lic_name ORDER BY cnt DESC"
    ).fetchall()

    print(f"Found {len(licenses)} distinct licenses")

    # Export by license categories
    for lic_row in licenses:
        lic_name = lic_row['lic_name'] or 'Unknown'
        safe_name = lic_name.replace('/', '_').replace(' ', '_')

        rows = conn.execute(
            """
            SELECT * FROM modules
            WHERE lic_name = ? AND module_name IS NOT NULL AND module_name != ''
            ORDER BY sample_index
            """,
            (lic_name,)
        ).fetchall()

        # Split into multiple files if too many
        total = len(rows)
        for i in range(0, total, modules_per_file):
            chunk = rows[i:i + modules_per_file]
            file_idx = i // modules_per_file
            filepath = output_dir / f"openrtl_{safe_name}_{file_idx:03d}.md"

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"# OpenRTL Modules - License: {lic_name}\n\n")
                f.write(f"*File {file_idx + 1} of {(total - 1) // modules_per_file + 1}*\n\n")

                for row in chunk:
                    f.write(format_module_doc(dict(row)))

            print(f"  Exported {filepath.name} ({len(chunk)} modules)")


def export_index(conn: sqlite3.Connection, output_dir: Path) -> None:
    """Export a searchable index file."""
    rows = conn.execute(
        """
        SELECT
            sample_index,
            module_name,
            lic_name,
            SUBSTR(llm_response, 1, 200) as desc_preview
        FROM modules
        WHERE module_name IS NOT NULL AND module_name != ''
        ORDER BY module_name
        """
    ).fetchall()

    index_path = output_dir / "_index.md"
    with open(index_path, 'w', encoding='utf-8') as f:
        f.write("# OpenRTLSet Module Index\n\n")
        f.write("| Index | Module Name | License | Description Preview |\n")
        f.write("|-------|-------------|---------|---------------------|\n")

        for row in rows:
            preview = (row['desc_preview'] or '').replace('\n', ' ').replace('|', '\\|')[:80]
            f.write(f"| {row['sample_index']} | `{row['module_name']}` | {row['lic_name']} | {preview}... |\n")

    print(f"  Exported {index_path.name} ({len(rows)} entries)")


def export_json_for_search(conn: sqlite3.Connection, output_dir: Path) -> None:
    """Export a JSON file for external search integration."""
    rows = conn.execute(
        """
        SELECT
            sample_index,
            module_name,
            lic_name,
            repo_url,
            llm_response
        FROM modules
        WHERE module_name IS NOT NULL AND module_name != ''
        """
    ).fetchall()

    data = [{
        'sample_index': r['sample_index'],
        'module_name': r['module_name'],
        'license': r['lic_name'],
        'repo_url': r['repo_url'],
        'description': r['llm_response'],
    } for r in rows]

    json_path = output_dir / "openrtl_modules.json"
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"  Exported {json_path.name} ({len(data)} entries)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export OpenRTLSet to knowledge documents.")
    parser.add_argument("--db", default="db/openrtlset.sqlite", help="SQLite database path")
    parser.add_argument("--output", default="knowledge", help="Output directory")
    parser.add_argument("--modules-per-file", type=int, default=100, help="Modules per markdown file")
    parser.add_argument("--format", choices=["markdown", "json", "all"], default="all",
                        help="Export format")
    args = parser.parse_args()

    db_path = Path(args.db)
    output_dir = Path(args.output)

    if not db_path.exists():
        print(f"Database not found: {db_path}")
        return

    print(f"Exporting from {db_path} to {output_dir}/")

    conn = connect_db(str(db_path))

    if args.format in ("markdown", "all"):
        print("\nExporting Markdown files by license category...")
        export_by_category(conn, output_dir, args.modules_per_file)

        print("\nExporting index...")
        export_index(conn, output_dir)

    if args.format in ("json", "all"):
        print("\nExporting JSON search index...")
        export_json_for_search(conn, output_dir)

    conn.close()
    print(f"\nDone. Output directory: {output_dir.absolute()}")
    print("\nNext steps:")
    print("  1. Review the exported files")
    print("  2. Click '娣诲姞鐭ヨ瘑' in 鏂囧績蹇爜 knowledge set")
    print("  3. Upload the .md files (or a zip archive)")


if __name__ == "__main__":
    main()

