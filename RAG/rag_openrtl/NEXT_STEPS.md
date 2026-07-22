# Next Steps

The current database is the first layer:

- SQLite stores module records and metadata.
- SQLite FTS5 provides keyword/full-text retrieval.
- Chroma stores local embedding vectors for semantic retrieval.
- Original OpenRTLSet Arrow data remains unchanged at `C:\OpenRTLSet`.

## Phase 2: Vector Index

Status: full description index and local API are available.

Current local embedding model:

```text
C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2
```

Current Chroma collections:

- `openrtlset_modules_mvp`: first 1k rows, description channel
- `openrtlset_modules_10k`: first 10k rows, description channel
- `openrtlset_modules_desc_all`: all 131,309 rows, description channel
- `openrtlset_modules_code_head_10k`: first 10k rows, code channel, `max_code_chars=2000`
- `openrtlset_modules_code_1k`: first 1k rows, code channel, `max_code_chars=4000`

Current local API:

```text
http://127.0.0.1:8765
```

Goal: optionally add code-channel vectors and connect the API to Codex skills.

Recommended implementation:

1. Add code-channel vectors after description search is validated.
   - Use collection `openrtlset_modules_code_all`.
   - Expect larger index and slower embedding because `full_code` is longer.

2. Add license-aware defaults.
   - Prefer permissive examples for code-generation prompts.
   - Keep GPL results visible for research, but do not copy code into generated deliverables by default.

3. Test stronger embedding models when downloads are stable.
   - Candidate: `BAAI/bge-m3`
   - Candidate: code-aware embedding model

4. Maintain two text channels per sample.
   - `description`: `llm_response`
   - `code`: `module_name + ioheader + full_code`

5. Store metadata with every vector.
   - `sample_index`
   - `module_name`
   - `repo_url`
   - `lic_name`
   - `channel`

The full description index took about 66 minutes on the current CPU path.

## Phase 3: RAG API

Status: available in `scripts/06_rag_api.py`.

Recommended routes:

- `GET /health`
- `POST /search/keyword`
- `POST /search/vector`
- `POST /search/hybrid`
- `POST /module`
- `POST /rag/context`

Next route to add:

- `POST /rag/answer`: retrieve evidence and call a local/cloud model.

`/rag/context` returns prompt-ready evidence blocks with module name, sample index, license, repo URL, I/O header, description, and optional code excerpt. Use it as the handoff boundary to local/cloud models.

Hybrid search should combine:

- SQLite FTS5 keyword matches.
- Vector similarity matches.
- License filtering.
- Optional module-name filtering.

Expected time: 2-3 days.

## Phase 4: Model Router

Goal: decide whether to answer with a local model or cloud model.

Initial policy:

- Use local model for RTL/code retrieval, private code, and dataset-grounded answers.
- Use cloud model only for high-level reasoning or final review, and only with selected snippets.
- Never send the full database or bulk RTL to cloud APIs by default.

Expected time: 1-2 days.

Current recommended implementation:

1. Add `/rag/answer` to call an OpenAI-compatible local endpoint when configured.
2. Keep `/rag/context` as a no-model fallback and debug surface.
3. Allow cloud calls only with selected evidence snippets, not bulk RTL.

## Phase 5: Skill Integration

Goal: let `build-hw-verify` retrieve examples from OpenRTLSet during RTL/testbench/debug/report steps.

Recommended skill boundary:

- New skill: `rag-openrtl-knowledge`
- Existing skill: `build-hw-verify`

`build-hw-verify` should call the RAG service only when it needs examples or prior-art references. It should still own the RTL generation, simulation, and debug loop.

Expected time: 1-2 days.

## Risks

- OpenRTLSet includes mixed licenses. Retrieval results must expose `lic_name` and `repo_url`.
- Some rows are testbenches, not synthesizable RTL modules. Add filtering before using examples for code generation.
- `children_index` is experimental and not fully reliable.
- Semantic search over code can be weaker than keyword search unless code-oriented embeddings are tested.
- Cloud fallback must be controlled to avoid sending large RTL snippets externally.


