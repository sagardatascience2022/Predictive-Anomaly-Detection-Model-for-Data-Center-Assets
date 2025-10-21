<#
Simple Demo Script for Anomaly Detection API
#>
param(
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000
)

$base = "http://" + $ApiHost + ":" + $Port

Write-Output "=== Simple Anomaly Detection Demo ==="
Write-Output "API URL: $base"

# Test server health
Write-Output "`n1. Testing server health..."
try {
    $health = Invoke-RestMethod -Uri ($base + "/health") -Method Get -TimeoutSec 5
    Write-Output "✅ Server is healthy: $($health.status)"
} catch {
    Write-Error "❌ Server not responding. Please start the server first:"
    Write-Output "   python start_server.py"
    exit 1
}

# Test scoring endpoint
Write-Output "`n2. Testing scoring endpoint..."
$testPayload = @{
    rows = @(
        @{ timestamp='2025-01-21T12:00:00'; server_id='test_server'; cpu=85.2; memory=75.3; disk=45.8 }
    )
} | ConvertTo-Json

try {
    $scoreResult = Invoke-RestMethod -Uri ($base + "/score") -Method Post -Body $testPayload -ContentType 'application/json' -TimeoutSec 5
    Write-Output "✅ Scoring working - detected anomaly: $($scoreResult.results[0].iso_anomaly)"
} catch {
    Write-Error "❌ Scoring failed: $_"
}

# Open dashboard
Write-Output "`n3. Opening dashboard..."
$dashboardUrl = $base + "/dashboard"
Write-Output "Dashboard URL: $dashboardUrl"
Start-Process $dashboardUrl

Write-Output "`n=== Demo Complete ==="
Write-Output "Dashboard should now be open in your browser!"
Write-Output "You can start the streaming demo from the dashboard interface."

