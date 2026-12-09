# Builds the frontend, uploads server secrets from .env to Cloudflare Pages, and deploys frontend + API together.
# Usage (from the project root):  .\scripts\deploy.ps1
param([string]$Project = "rk-resume-ai")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) { throw ".env not found. Copy .env.example to .env and fill it in." }

$cfg = @{}
Get-Content $envFile | ForEach-Object {
  if ($_ -match '^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*(#.*)?$' -and $Matches[2] -ne "") { $cfg[$Matches[1]] = $Matches[2].Trim() }
}
$required = "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "NVIDIA_API_KEY", "RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "GITHUB_DB_REPO", "GITHUB_DB_TOKEN", "ADMIN_EMAILS"
$missing = $required | Where-Object { -not $cfg.ContainsKey($_) }
if ($missing) { throw "Missing values in .env: $($missing -join ', ')" }

# Public (browser) values are baked in at build time. Secrets never go into the build.
$env:NEXT_PUBLIC_SUPABASE_URL = $cfg["SUPABASE_URL"]
$env:NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = $cfg["SUPABASE_PUBLISHABLE_KEY"]
$env:NEXT_PUBLIC_RAZORPAY_KEY_ID = $cfg["RAZORPAY_KEY_ID"]

Push-Location (Join-Path $root "frontend")
try {
  npm install --no-audit --no-fund
  npm run build

  $secrets = @{}
  foreach ($k in $required + "AI_MODEL", "AI_MODEL_FAST", "AI_MODEL_PREMIUM", "AI_VISION_MODEL", "NVIDIA_BASE_URL", "NVIDIA_INTERVIEW_MODEL", "NVIDIA_CHAT_MODEL", "RAZORPAY_WEBHOOK_SECRET", "TEST_ACCOUNT_EMAIL", "GITHUB_DB_PATH", "GITHUB_DB_DIR", "ADZUNA_APP_ID", "ADZUNA_APP_KEY") { if ($cfg.ContainsKey($k)) { $secrets[$k] = $cfg[$k] } }
  $tmp = Join-Path $env:TEMP "rk-secrets.json"
  $secrets | ConvertTo-Json | Set-Content $tmp -Encoding UTF8
  try { npx wrangler@4 pages secret bulk $tmp --project-name $Project } finally { Remove-Item $tmp -Force }

  npx wrangler@4 pages deploy out --project-name $Project --branch main --commit-dirty=true
} finally { Pop-Location }
