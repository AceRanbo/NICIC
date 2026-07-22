# GitLab Upload Guide

Target:

```text
Project: http://192.168.0.188/AI4IC/ai4ic
Branch:  yyh-dev
```

## Current Limitation

`git` is not available in the current Windows PATH, so this environment cannot run `git add`, `git commit`, or `git push` directly.

Install Git or add it to PATH before command-line upload.

## Recommended Upload

### 1. Commit Source Files

Upload or commit the contents of:

```text
C:\AI4IC\delivery_artifacts\source_release.zip
```

to branch:

```text
yyh-dev
```

Equivalent Git commands after Git is installed:

```powershell
cd C:\AI4IC
git remote add origin http://192.168.0.188/AI4IC/ai4ic.git
git fetch origin
git checkout yyh-dev
git add .gitignore DELIVERY.md MANIFEST.md RESTORE.md GITLAB_UPLOAD.md
git add RAG/rag_openrtl/README.md RAG/rag_openrtl/NEXT_STEPS.md RAG/rag_openrtl/requirements.txt
git add RAG/rag_openrtl/scripts RAG/rag_openrtl/reports/inventory.json
git commit -m "Add OpenRTLSet local RAG delivery"
git push origin yyh-dev
```

If the remote already exists, use:

```powershell
git remote set-url origin http://192.168.0.188/AI4IC/ai4ic.git
```

### 2. Upload Large Artifacts

Upload these files as GitLab Release assets, Generic Package files, or manually attached project files:

```text
C:\AI4IC\delivery_artifacts\openrtlset_sqlite.zip
C:\AI4IC\delivery_artifacts\openrtlset_chroma_vectors.zip
C:\AI4IC\delivery_artifacts\all-MiniLM-L6-v2_model.zip
C:\AI4IC\delivery_artifacts\artifact_manifest.json
```

Do not commit these large archives into normal Git history unless Git LFS is explicitly enabled and storage quota has been checked.

## Restore Check

After downloading the source and artifact archives, follow:

```text
RESTORE.md
```



