import argparse
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

import chromadb
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=5, ge=1, le=50)
    candidates: int = Field(default=20, ge=1, le=200)
    collection: str | None = None
    license_allow: list[str] | None = None
    license_deny: list[str] | None = None


class ModuleFetchRequest(BaseModel):
    sample_index: int


class RagContextRequest(SearchRequest):
    include_code: bool = True
    max_code_chars: int = Field(default=1600, ge=0, le=12000)
    max_description_chars: int = Field(default=1200, ge=0, le=12000)


class RagService:
    def __init__(
        self,
        db_path: str,
        persist_dir: str,
        collection_name: str,
        model_path: str,
    ) -> None:
        self.db_path = db_path
        self.persist_dir = persist_dir
        self.collection_name = collection_name
        self.model_path = model_path

        if not Path(db_path).exists():
            raise FileNotFoundError(f"SQLite database not found: {db_path}")
        if not Path(persist_dir).exists():
            raise FileNotFoundError(f"Chroma persist directory not found: {persist_dir}")
        if not Path(model_path).exists():
            raise FileNotFoundError(f"Embedding model path not found: {model_path}")

        self.chroma_client = chromadb.PersistentClient(path=persist_dir)
        self.collection = self.chroma_client.get_collection(collection_name)
        self.collections: dict[str, Any] = {collection_name: self.collection}
        self.model = SentenceTransformer(model_path)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def health(self) -> dict[str, Any]:
        with self.connect() as conn:
            module_count = conn.execute("SELECT COUNT(*) FROM modules;").fetchone()[0]
        return {
            "status": "ok",
            "db": self.db_path,
            "modules": module_count,
            "persist_dir": self.persist_dir,
            "default_collection": self.collection_name,
            "default_collection_count": self.collection.count(),
            "collections": {
                collection.name: self.chroma_client.get_collection(collection.name).count()
                for collection in self.chroma_client.list_collections()
            },
            "model": self.model_path,
        }

    def get_collection(self, collection_name: str | None = None) -> Any:
        name = collection_name or self.collection_name
        if name not in self.collections:
            try:
                self.collections[name] = self.chroma_client.get_collection(name)
            except Exception as exc:
                raise KeyError(name) from exc
        return self.collections[name]

    def _license_ok(self, row: dict[str, Any], req: SearchRequest) -> bool:
        lic = row.get("lic_name") or ""
        if req.license_allow and lic not in req.license_allow:
            return False
        if req.license_deny and lic in req.license_deny:
            return False
        return True

    def keyword_search(self, req: SearchRequest) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    m.sample_index,
                    m.module_name,
                    m.lic_name,
                    m.repo_url,
                    snippet(modules_fts, 4, '[', ']', ' ... ', 36) AS snippet
                FROM modules_fts
                JOIN modules m ON m.sample_index = modules_fts.sample_index
                WHERE modules_fts MATCH ?
                ORDER BY rank
                LIMIT ?;
                """,
                (req.query, req.candidates),
            ).fetchall()
        results = [dict(row) | {"source": "fts"} for row in rows]
        return [row for row in results if self._license_ok(row, req)][: req.limit]

    def vector_search(self, req: SearchRequest) -> list[dict[str, Any]]:
        embedding = self.model.encode([req.query], normalize_embeddings=True).tolist()[0]
        try:
            collection = self.get_collection(req.collection)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"collection not found: {req.collection}")
        raw = collection.query(query_embeddings=[embedding], n_results=req.candidates)

        rows: list[dict[str, Any]] = []
        ids = raw.get("ids", [[]])[0]
        docs = raw.get("documents", [[]])[0]
        metas = raw.get("metadatas", [[]])[0]
        distances = raw.get("distances", [[]])[0]
        for item_id, doc, meta, distance in zip(ids, docs, metas, distances):
            row = {
                "sample_index": meta.get("sample_index"),
                "module_name": meta.get("module_name", ""),
                "lic_name": meta.get("lic_name", ""),
                "repo_url": meta.get("repo_url", ""),
                "channel": meta.get("channel", ""),
                "vector_id": item_id,
                "distance": distance,
                "snippet": (doc or "").replace("\n", " ")[:900],
                "source": "vector",
                "collection": collection.name,
            }
            if self._license_ok(row, req):
                rows.append(row)
        return rows[: req.limit]

    def hybrid_search(self, req: SearchRequest) -> list[dict[str, Any]]:
        candidate_req_data = req.model_dump()
        candidate_req_data["limit"] = req.candidates
        fts_rows = self.keyword_search(SearchRequest(**candidate_req_data))
        vector_rows = self.vector_search(SearchRequest(**candidate_req_data))
        scores: dict[int, float] = defaultdict(float)
        records: dict[int, dict[str, Any]] = {}
        k = 60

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

        merged = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return [records[idx] | {"score": score} for idx, score in merged[: req.limit]]

    def fetch_module(self, sample_index: int) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT
                    sample_index,
                    module_name,
                    ioheader,
                    verilog_code,
                    full_code,
                    llm_response,
                    repo_url,
                    lic_name,
                    children_index_json,
                    code_len,
                    desc_len
                FROM modules
                WHERE sample_index = ?;
                """,
                (sample_index,),
            ).fetchone()
        if row is None:
            raise KeyError(sample_index)
        return dict(row)

    def build_context(self, req: RagContextRequest) -> dict[str, Any]:
        search_req = SearchRequest(**req.model_dump(exclude={
            "include_code",
            "max_code_chars",
            "max_description_chars",
        }))
        results = self.hybrid_search(search_req)
        evidence: list[dict[str, Any]] = []

        for rank, result in enumerate(results, start=1):
            module = self.fetch_module(int(result["sample_index"]))
            description = module.get("llm_response") or ""
            code = module.get("full_code") or ""
            item = {
                "rank": rank,
                "sample_index": module["sample_index"],
                "module_name": module["module_name"],
                "license": module["lic_name"],
                "repo_url": module["repo_url"],
                "retrieval_score": result.get("score"),
                "retrieval_sources": result.get("sources", [result.get("source")]),
                "ioheader": module.get("ioheader") or "",
                "description": description[: req.max_description_chars],
            }
            if req.include_code:
                item["code_excerpt"] = code[: req.max_code_chars]
            evidence.append(item)

        context_blocks = []
        for item in evidence:
            block = [
                f"[{item['rank']}] module={item['module_name']} sample_index={item['sample_index']}",
                f"license={item['license']}",
                f"repo={item['repo_url']}",
                "ioheader:",
                item["ioheader"],
                "description:",
                item["description"],
            ]
            if req.include_code:
                block.extend(["code_excerpt:", item.get("code_excerpt", "")])
            context_blocks.append("\n".join(block))

        prompt_context = (
            "Use the following retrieved OpenRTLSet evidence as references. "
            "Respect each item's license and do not copy GPL code into deliverables unless explicitly allowed.\n\n"
            + "\n\n---\n\n".join(context_blocks)
        )

        return {
            "query": req.query,
            "collection": req.collection or self.collection_name,
            "evidence": evidence,
            "prompt_context": prompt_context,
        }


def create_app(service: RagService) -> FastAPI:
    app = FastAPI(title="OpenRTLSet RAG API", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return service.health()

    @app.post("/search/keyword")
    def keyword(req: SearchRequest) -> dict[str, Any]:
        return {"results": service.keyword_search(req)}

    @app.post("/search/vector")
    def vector(req: SearchRequest) -> dict[str, Any]:
        return {"results": service.vector_search(req)}

    @app.post("/search/hybrid")
    def hybrid(req: SearchRequest) -> dict[str, Any]:
        return {"results": service.hybrid_search(req)}

    @app.post("/module")
    def module(req: ModuleFetchRequest) -> dict[str, Any]:
        try:
            return service.fetch_module(req.sample_index)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"sample_index not found: {req.sample_index}")

    @app.post("/rag/context")
    def rag_context(req: RagContextRequest) -> dict[str, Any]:
        return service.build_context(req)

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the local OpenRTLSet RAG API.")
    parser.add_argument("--db", default="db/openrtlset.sqlite")
    parser.add_argument("--persist-dir", default="vectors/chroma")
    parser.add_argument("--collection", default="openrtlset_modules_desc_all")
    parser.add_argument("--model", default="models/all-MiniLM-L6-v2")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    service = RagService(
        db_path=args.db,
        persist_dir=args.persist_dir,
        collection_name=args.collection,
        model_path=args.model,
    )
    app = create_app(service)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()

