param([string]$Key = "")
# Exit 0 = key valid, 1 = invalid/unreachable, 2 = empty key
if ([string]::IsNullOrWhiteSpace($Key)) { exit 2 }
try {
    $uri = "https://generativelanguage.googleapis.com/v1beta/models?key=$Key"
    $resp = Invoke-RestMethod -Uri $uri -TimeoutSec 25 -ErrorAction Stop
    if ($resp -and $resp.models -and $resp.models.Count -gt 0) { exit 0 }
    exit 1
} catch {
    exit 1
}
