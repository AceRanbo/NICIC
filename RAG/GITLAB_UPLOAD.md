# GitLab Upload Guide

Target:

```text
Project: http://192.168.0.188/AI4IC/ai4ic
Branch:  yyh-dev
```

## Current Limitation

The delivery uses normal Git for source files and GitLab Package Registry for
large runtime artifacts.

In this workspace, portable Git is available at:

```text
C:\AI4IC\tools\mingit\cmd\git.exe
```

## Recommended Upload

### 1. Commit Source Files

Commit the contents of:

```text
RAG/
```

to branch:

```text
yyh-dev
```

Equivalent Git commands:

```powershell
cd C:\AI4IC\gitlab_ai4ic
& 'C:\AI4IC\tools\mingit\cmd\git.exe' checkout yyh-dev
& 'C:\AI4IC\tools\mingit\cmd\git.exe' add RAG
& 'C:\AI4IC\tools\mingit\cmd\git.exe' commit -m "Add OpenRTLSet RAG updates"
& 'C:\AI4IC\tools\mingit\cmd\git.exe' push origin yyh-dev
```

If the remote already exists, use:

```powershell
& 'C:\AI4IC\tools\mingit\cmd\git.exe' remote set-url origin http://192.168.0.188/AI4IC/ai4ic.git
```

### 2. Upload Large Artifacts

Upload these files as GitLab Generic Package files:

```text
C:\AI4IC\delivery_artifacts\openrtlset_sqlite.zip
C:\AI4IC\delivery_artifacts\openrtlset_chroma_vectors.zip
C:\AI4IC\delivery_artifacts\all-MiniLM-L6-v2_model.zip
C:\AI4IC\delivery_artifacts\final_artifact_manifest.json
```

Do not commit these large archives into normal Git history unless Git LFS is explicitly enabled and storage quota has been checked.

Current package target:

```text
Package: openrtlset-rag / v0.1.0
URL:     http://192.168.0.188/AI4IC/ai4ic/-/packages
```

## Restore Check

After downloading the source and artifact archives, follow:

```text
RESTORE.md
```



