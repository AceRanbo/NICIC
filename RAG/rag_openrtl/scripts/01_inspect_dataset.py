import argparse
import json
from pathlib import Path

from datasets import load_from_disk


def compact_sample(row: dict) -> dict:
    result = {}
    for key, value in row.items():
        if isinstance(value, str):
            result[key] = {
                "type": "string",
                "length": len(value),
                "preview": value[:300],
            }
        elif isinstance(value, list):
            result[key] = {
                "type": "list",
                "length": len(value),
                "preview": value[:10],
            }
        else:
            result[key] = {
                "type": type(value).__name__,
                "value": value,
            }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect a local OpenRTLSet HuggingFace dataset.")
    parser.add_argument("--dataset", default=r"C:\OpenRTLSet\dataset", help="Path to local dataset directory.")
    parser.add_argument("--out", default="reports/inventory.json", help="Output JSON report path.")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset path does not exist: {dataset_path}")

    ds = load_from_disk(str(dataset_path))
    sample_count = min(5, len(ds))
    samples = [compact_sample(ds[i]) for i in range(sample_count)]

    report = {
        "dataset_path": str(dataset_path),
        "num_rows": len(ds),
        "features": {name: str(feature) for name, feature in ds.features.items()},
        "sample_count": sample_count,
        "samples": samples,
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "dataset_path": str(dataset_path),
        "num_rows": len(ds),
        "columns": list(ds.features.keys()),
        "report": str(out_path),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

