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

$compose = @('compose', '--env-file', $envFile, '-f', (Join-Path $root 'docker-compose.yml'), '-f', (Join-Path $root 'docker-compose.share.yml'))

if ($Stop) {
    & docker @compose stop
    exit $LASTEXITCODE
}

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
& docker @compose up -d --build db redis backend frontend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "Open: $url/ru"
