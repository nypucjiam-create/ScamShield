# Opens the site to colleagues: .\scripts\share.ps1        Closes it: .\scripts\share.ps1 -Stop
# The address is new on every start and works while this computer and Docker are on.
param([switch]$Stop)
$root = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $root '.env.share'   # gitignored by ".env.*"

function New-Secret {
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

if (-not (Test-Path $envFile)) {
    $lines = 'SECRET_KEY', 'API_KEY_PEPPER', 'WEBHOOK_SECRET_SANDBOX', 'POSTGRES_PASSWORD' | ForEach-Object { "$_=$(New-Secret)" }
    [IO.File]::WriteAllLines($envFile, [string[]]$lines)
}

# The root .env (gitignored) holds settings shared with the local site, e.g. the Gmail SMTP account for emails.
$mainEnv = Join-Path $root '.env'
$envFiles = @()
if (Test-Path $mainEnv) {
    $envFiles += @('--env-file', $mainEnv)
    $pg = Select-String -Path $mainEnv -Pattern '^\s*POSTGRES_PASSWORD\s*=\s*(.+)$' | Select-Object -First 1
    if ($pg) { $env:MAIN_POSTGRES_PASSWORD = $pg.Matches[0].Groups[1].Value.Trim() }
}
$envFiles += @('--env-file', $envFile)
$compose = @('compose') + $envFiles + @('-f', (Join-Path $root 'docker-compose.yml'), '-f', (Join-Path $root 'docker-compose.share.yml'))

if ($Stop) {
    & docker @compose stop
    exit $LASTEXITCODE
}

# Accounts live in the local site's database, so that stack's database must be up.
& docker compose -f (Join-Path $root 'docker-compose.yml') up -d db
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# The tunnel goes first: links in invitations and emails need the address it gets.
& docker @compose up -d --force-recreate --no-deps tunnel
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$url = $null
for ($i = 0; $i -lt 30 -and -not $url; $i++) {
    Start-Sleep -Seconds 2
    # cloudflared logs to stderr, and Windows PowerShell turns redirected stderr into errors.
    $log = & cmd /c "docker logs scamshield-share-tunnel-1 2>&1"
    $found = [regex]::Match(($log -join "`n"), 'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com')
    if ($found.Success) { $url = $found.Value }
}
if (-not $url) {
    Write-Output 'The tunnel did not get an address. Check: docker logs scamshield-share-tunnel-1'
    exit 1
}

$env:PUBLIC_BASE_URL = $url
$env:CORS_ORIGINS = $url
& docker @compose up -d --build redis backend frontend
& docker @compose stop db 2>$null | Out-Null   # the share stack's own database is no longer used
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "Open: $url/ru"
