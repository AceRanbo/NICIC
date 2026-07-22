# OpenRTLSet RAG Development Document

## 1. Purpose

This document describes the implemented OpenRTLSet local database and RAG
system. It is intended for developers who need to restore, inspect, extend, or
operate the delivered work.

The current milestone builds a reproducible local retrieval layer over the
OpenRTLSet dataset. It supports keyword search, semantic vector search, hybrid
retrieval, module record lookup, and prompt-ready context generation for later
integration with local or cloud large language models.

## 2. Scope

Implemented:

- Dataset inspection for the local OpenRTLSet Arrow files.
- SQLite database with one row per module-level sample.
- SQLite FTS5 index for keyword and full-text retrieval.
- Chroma persistent vector store for semantic retrieval.
- Local SentenceTransformer embedding model.
- FastAPI service exposing search and RAG context endpoints.
- Delivery packaging for source files and generated runtime artifacts.

Not implemented yet:

- Direct answer generation through a local or cloud LLM.
- Production authentication, authorization, and audit logging.
- Full code-channel vector index for all 131,309 rows.
- License-aware automatic code generation policy enforcement.
- Integration into the hardware generation skill workflow.

## 3. Data Source

The source dataset was provided outside Git and restored locally at:

```text
C:\OpenRTLSet\dataset
```

Expected files:

```text
data-00000-of-00003.arrow
data-00001-of-00003.arrow
data-00002-of-00003.arrow
dataset_info.json
state.json
```

The original dataset is intentionally not committed to the Git repository.

## 4. Repository Layout

Delivered source path:

```text
RAG/rag_openrtl/
```

Important files:

```text
RAG/rag_openrtl/README.md
RAG/rag_openrtl/NEXT_STEPS.md
RAG/rag_openrtl/requirements.txt
RAG/rag_openrtl/scripts/01_inspect_dataset.py
RAG/rag_openrtl/scripts/02_build_sqlite.py
RAG/rag_openrtl/scripts/03_query_sqlite.py
RAG/rag_openrtl/scripts/04_build_chroma.py
RAG/rag_openrtl/scripts/05_hybrid_search.py
RAG/rag_openrtl/scripts/06_rag_api.py
RAG/rag_openrtl/scripts/07_export_knowledge.py
RAG/rag_openrtl/scripts/07_prepare_delivery.ps1
RAG/rag_openrtl/scripts/start_rag_api.ps1
RAG/rag_openrtl/reports/inventory.json
```

Large generated runtime artifacts are excluded from normal Git history and are
stored in the GitLab Package Registry.

## 5. SQLite Database Design

Runtime database:

```text
RAG/rag_openrtl/db/openrtlset.sqlite
```

Main table:

```text
modules
```

Each row represents one OpenRTLSet sample. Key fields:

- `sample_index`: stable sample identifier.
- `module_name`: module name extracted from the dataset.
- `ioheader`: module interface/header text.
- `verilog_code`: Verilog code body when available.
- `full_code`: complete code content used for retrieval context.
- `llm_response`: natural-language description from the dataset.
- `repo_url`: upstream source repository URL.
- `lic_name`: upstream license name.
- `children_index_json`: serialized child metadata.
- `code_len`: code length statistic.
- `desc_len`: description length statistic.

Full-text index:

```text
modules_fts
```

The FTS5 index supports keyword retrieval over module name, code, description,
repository URL, and license metadata.

Current database row count:

```text
131,309
```

## 6. Vector Store Design

Runtime vector store:

```text
RAG/rag_openrtl/vectors/chroma
```

Embedding model:

```text
RAG/rag_openrtl/models/all-MiniLM-L6-v2
```

Current important collections:

- `openrtlset_modules_desc_all`: full description vectors for all 131,309 rows.
- `openrtlset_modules_code_head_10k`: code-head vectors for the first 10,000 rows.

The description collection is the default because it is complete and faster to
build. The code-head collection is useful for development experiments, but it is
not yet a full-code production index.

Vector metadata includes:

- `sample_index`
- `module_name`
- `repo_url`
- `lic_name`
- `channel`

## 7. Retrieval Flow

The system supports three retrieval modes:

1. Keyword search
   - Uses SQLite FTS5.
   - Works well for exact terms such as protocol names, signal names, license
     names, and module names.

2. Vector search
   - Uses Chroma and the local SentenceTransformer model.
   - Works well for natural-language intent queries.

3. Hybrid search
   - Runs keyword and vector search.
   - Combines results with reciprocal-rank style scoring.
   - Returns a more stable candidate list than either method alone.

The `/rag/context` endpoint builds prompt-ready evidence blocks from hybrid
retrieval results. This endpoint is the current handoff boundary between the
database layer and future local or cloud LLM answer generation.

## 8. API Service

Service implementation:

```text
RAG/rag_openrtl/scripts/06_rag_api.py
```

Default URL:

```text
http://127.0.0.1:8765
```

Available endpoints:

- `GET /health`
- `POST /search/keyword`
- `POST /search/vector`
- `POST /search/hybrid`
- `POST /module`
- `POST /rag/context`

The API is currently designed for local workstation use. It does not include
authentication or network hardening.

## 9. Local Model and Cloud Model Boundary

The current delivered system does not call a text-generation model directly.
It prepares retrieval context for a future model layer.

Recommended responsibility split:

- Local embedding model:
  - Generate query embeddings.
  - Support semantic retrieval against the local Chroma index.
  - Keep dataset retrieval private and offline.

- Local LLM on the RTX workstation:
  - Answer questions involving private RTL or large local snippets.
  - Draft RTL based on retrieved evidence.
  - Run iterative local experiments without sending source data to external APIs.

- Cloud LLM:
  - Perform higher-level reasoning, summarization, review, and report writing.
  - Receive only selected, license-aware snippets from `/rag/context`.
  - Avoid receiving the complete dataset or bulk RTL by default.

The next milestone should add an explicit model-router layer instead of calling
cloud services directly from retrieval scripts.

## 10. Validation Performed

Validated results in this milestone:

- Local SQLite database built with 131,309 module rows.
- SQLite FTS5 retrieval available.
- Chroma full description collection built with 131,309 vectors.
- Chroma code-head development collection built with 10,000 vectors.
- FastAPI script implemented with health, search, module lookup, and context
  generation endpoints.
- Source files committed to GitLab branch `yyh-dev`.
- Large runtime artifacts uploaded to GitLab Package Registry.

## 11. Known Issues and Risks

- License metadata must be preserved in all downstream use. Some examples may
  not be suitable for direct code reuse.
- Some OpenRTLSet rows may be testbenches, fragments, or non-synthesizable
  examples.
- Full-code embedding is more expensive than description embedding.
- CPU embedding was slow on the current environment because CUDA was not
  exposed to PyTorch.
- The API binds to `127.0.0.1` by default. Other machines cannot access it
  unless it is started with a different host and firewall rules allow access.
- Package Registry artifacts are required for a complete runtime restore.

## 12. Recommended Next Work

1. Add `/rag/answer`.
   - Retrieve evidence with `/rag/context`.
   - Send selected evidence to a local or cloud LLM.
   - Return answer plus citations to `sample_index`, license, and repository.

2. Build full code-channel vectors.
   - Collection: `openrtlset_modules_code_head_all` or
     `openrtlset_modules_code_all`.
   - Prefer GPU acceleration on the RTX workstation.

3. Add filtering.
   - Synthesizable RTL only.
   - License allow/deny defaults.
   - Protocol or design-domain tags.

4. Integrate with hardware workflow.
   - Keep RAG as a reference provider.
   - Keep RTL generation, simulation, and verification in the hardware skill.

5. Add evaluation.
   - Create representative query sets.
   - Track keyword, vector, and hybrid result quality.
   - Record latency and retrieval accuracy.
