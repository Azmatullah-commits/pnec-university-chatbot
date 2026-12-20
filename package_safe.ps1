$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$stage = Join-Path ([System.IO.Path]::GetTempPath()) (
    "asknust-package-" + [Guid]::NewGuid().ToString("N")
)
$zipPath = Join-Path $projectRoot "dist\asknust-submission.zip"
$requiredFiles = @(
    ".gitignore",
    ".env.example",
    "README.md",
    "requirements.txt",
    "app.py",
    "main.py",
    "chatbot.py",
    "clean_chunks.py",
    "ai_response.py",
    "train_model.py",
    "text_normalization.py",
    "test_chatbot_retrieval.py",
    "test_clean_chunks.py",
    "test_app.py",
    "test_gemini.py",
    "package_safe.ps1",
    "index.html",
    "data\processed\pnec_knowledge.jsonl",
    "assets\asknust-logo.webp",
    "assets\nust-emblem.webp",
    "assets\pnec-jauhar-emblem.webp"
)
$secretPatterns = @(
    'AIza[0-9A-Za-z_-]{30,}',
    '\bsk-[A-Za-z0-9_-]{20,}\b',
    '\bgh[pousr]_[A-Za-z0-9_]{20,}\b',
    '-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
    '(?i)(?:api[_-]?key|password|passwd|secret|access[_-]?token)\s*[:=]\s*[''"](?!(?:replace|your|placeholder|example|changeme))[^''"]{8,}[''"]',
    '(?i)(?:api[_-]?key|password|passwd|secret|access[_-]?token)\s*[:=]\s*(?!os\.getenv|st\.secrets|none|null|placeholder|replace[-_ ]|your[-_ ])[A-Za-z0-9_./+-]{12,}'
)

Push-Location $projectRoot
try {
    & python clean_chunks.py
    if ($LASTEXITCODE -ne 0) {
        throw "The data cleaner failed; refusing to package."
    }

    foreach ($relativePath in $requiredFiles) {
        $source = Join-Path $projectRoot $relativePath
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
            throw "Required submission file is missing: $relativePath"
        }
    }

    New-Item -ItemType Directory -Path $stage | Out-Null
    foreach ($relativePath in $requiredFiles) {
        $source = Join-Path $projectRoot $relativePath
        $destination = Join-Path $stage $relativePath
        $destinationDirectory = Split-Path -Parent $destination
        New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
        Copy-Item -LiteralPath $source -Destination $destination
    }

    $findings = @()
    $textFiles = Get-ChildItem -LiteralPath $stage -File -Recurse |
        Where-Object {
            $_.Extension -in @(
                ".py", ".md", ".txt", ".csv", ".json", ".jsonl",
                ".html", ".ps1", ".toml", ".example"
            ) -or $_.Name -eq ".gitignore"
        }
    foreach ($file in $textFiles) {
        $relativePath = $file.FullName.Substring($stage.Length + 1)
        $lineNumber = 0
        foreach ($line in [System.IO.File]::ReadLines($file.FullName)) {
            $lineNumber++
            foreach ($pattern in $secretPatterns) {
                if ($line -match $pattern) {
                    $findings += "{0}:{1}" -f $relativePath, $lineNumber
                    break
                }
            }
        }
    }
    if ($findings.Count -gt 0) {
        throw (
            "Potential credential literals detected; packaging aborted. " +
            "Review these locations without sharing their values: " +
            ($findings -join ", ")
        )
    }

    New-Item -ItemType Directory -Path (Split-Path -Parent $zipPath) -Force |
        Out-Null
    if (Test-Path -LiteralPath $zipPath) {
        throw "Archive already exists; move it before creating another package."
    }
    Compress-Archive -Path (Join-Path $stage "*") `
        -DestinationPath $zipPath -CompressionLevel Optimal
    Write-Output "Created safe submission archive: $zipPath"
}
finally {
    Pop-Location
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
