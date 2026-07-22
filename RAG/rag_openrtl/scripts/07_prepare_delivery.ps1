param(
  [string]$Root = "C:\AI4IC",
  [string]$OutDir = "C:\AI4IC\delivery_artifacts"
)

$ErrorActionPreference = "Stop"

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$items = @(
  @{
    Name = "openrtlset_sqlite.zip"
    Path = Join-Path $Root "RAG\rag_openrtl\db\openrtlset.sqlite"
  },
  @{
    Name = "openrtlset_chroma_vectors.zip"
    Path = Join-Path $Root "RAG\rag_openrtl\vectors"
  },
  @{
    Name = "all-MiniLM-L6-v2_model.zip"
    Path = Join-Path $Root "RAG\rag_openrtl\models\all-MiniLM-L6-v2"
  }
)

$manifest = @()

foreach ($item in $items) {
  $target = Join-Path $OutDir $item.Name
  if (Test-Path $target) {
    Remove-Item -LiteralPath $target -Force
  }

  Compress-Archive -LiteralPath $item.Path -DestinationPath $target -CompressionLevel Optimal
  $hash = Get-FileHash -Algorithm SHA256 -LiteralPath $target
  $file = Get-Item -LiteralPath $target
  $manifest += [PSCustomObject]@{
    artifact = $file.Name
    bytes = $file.Length
    sha256 = $hash.Hash
    source = $item.Path
  }
}

$manifestPath = Join-Path $OutDir "artifact_manifest.json"
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding UTF8

$manifest | Format-Table -AutoSize
Write-Host "Artifact manifest: $manifestPath"


