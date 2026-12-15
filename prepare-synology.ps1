param(
    [string]$OutputDirectory = (Join-Path $PSScriptRoot "synology-deploy")
)

$ErrorActionPreference = "Stop"
$sourceRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$outputParent = Split-Path -Parent $OutputDirectory
if (-not (Test-Path -LiteralPath $outputParent)) {
    New-Item -ItemType Directory -Path $outputParent | Out-Null
}

if (Test-Path -LiteralPath $OutputDirectory) {
    throw "Output directory already exists: $OutputDirectory`nRename or remove it before preparing a new package."
}

New-Item -ItemType Directory -Path $OutputDirectory | Out-Null
New-Item -ItemType Directory -Path (Join-Path $OutputDirectory "data") | Out-Null

Copy-Item -LiteralPath (Join-Path $sourceRoot "app.py") -Destination $OutputDirectory
Copy-Item -LiteralPath (Join-Path $sourceRoot "requirements.txt") -Destination $OutputDirectory
Copy-Item -LiteralPath (Join-Path $sourceRoot "Dockerfile") -Destination $OutputDirectory
Copy-Item -LiteralPath (Join-Path $sourceRoot ".dockerignore") -Destination $OutputDirectory
Copy-Item -LiteralPath (Join-Path $sourceRoot "renbao-sync-extension") -Destination $OutputDirectory -Recurse
Copy-Item -LiteralPath (Join-Path $sourceRoot "compose.yaml") -Destination $OutputDirectory
Copy-Item -LiteralPath (Join-Path $sourceRoot "templates") -Destination $OutputDirectory -Recurse
Copy-Item -LiteralPath (Join-Path $sourceRoot "static") -Destination $OutputDirectory -Recurse
Copy-Item -LiteralPath (Join-Path $sourceRoot "care.db") -Destination (Join-Path $OutputDirectory "data\care.db")

$secretBytes = New-Object byte[] 48
$random = [Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $random.GetBytes($secretBytes)
} finally {
    $random.Dispose()
}
$secret = [Convert]::ToBase64String($secretBytes)
Set-Content -LiteralPath (Join-Path $OutputDirectory ".env") -Value @(
    "CARE_SECRET_KEY=$secret"
    "CARE_SECURE_COOKIES=0"
) -Encoding utf8

Write-Host "Prepared Synology deployment folder: $OutputDirectory"
Write-Warning "This folder contains personal data and a private application secret. Keep it private."
