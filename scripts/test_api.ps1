param(
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000,
    [switch]$Dashboard,
    [switch]$Demo
)

$base = "http://${ApiHost}:${Port}"

Write-Output "=== Enhanced Anomaly Detection API Test ==="
Write-Output "Base URL: $base"

# Health check
Write-Output "`n1. Health Check:"
try {
    $h = Invoke-RestMethod -Uri "$base/health" -Method Get -TimeoutSec 5
    $h | ConvertTo-Json -Depth 3 | Write-Output
} catch {
    Write-Error "Health check failed: $_"
}

# Score test
Write-Output "`n2. Score Test:"
$payload = @{ 
    rows = @(
        @{ timestamp='2025-01-21T12:00:00'; server_id='server_1'; cpu=20.5; memory=30.0; disk=10.1 },
        @{ timestamp='2025-01-21T12:00:00'; server_id='server_2'; cpu=85.2; memory=75.3; disk=45.8 }
    ) 
} | ConvertTo-Json
try {
    $res = Invoke-RestMethod -Uri "$base/score" -Method Post -Body $payload -ContentType 'application/json' -TimeoutSec 5
    $res | ConvertTo-Json -Depth 6 | Write-Output
} catch {
    Write-Error "Score request failed: $_"
}

# Demo controls
if ($Demo) {
    Write-Output "`n3. Demo Controls:"
    
    # Start demo
    Write-Output "Starting demo..."
    $demoConfig = @{
        servers = 3
        interval_seconds = 3.0
        duration_minutes = 5
        anomaly_probability = 0.2
    } | ConvertTo-Json
    
    try {
        $demoStart = Invoke-RestMethod -Uri "$base/demo/start" -Method Post -Body $demoConfig -ContentType 'application/json' -TimeoutSec 5
        $demoStart | ConvertTo-Json -Depth 3 | Write-Output
        
        Write-Output "Demo started! Check dashboard at $base/dashboard"
        Write-Output "Press any key to stop demo..."
        $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
        
        # Stop demo
        Write-Output "Stopping demo..."
        $demoStop = Invoke-RestMethod -Uri "$base/demo/stop" -Method Post -TimeoutSec 5
        $demoStop | ConvertTo-Json -Depth 3 | Write-Output
    } catch {
        Write-Error "Demo control failed: $_"
    }
}

# Dashboard info
if ($Dashboard) {
    Write-Output "`n4. Dashboard:"
    Write-Output "Open your browser and navigate to: $base/dashboard"
    Write-Output "This will show real-time anomaly detection with interactive charts"
}

Write-Output "`n=== Test Complete ==="
Write-Output "Available endpoints:"
Write-Output "  - GET  $base/health"
Write-Output "  - POST $base/score"
Write-Output "  - GET  $base/dashboard"
Write-Output "  - POST $base/demo/start"
Write-Output "  - POST $base/demo/stop"
Write-Output "  - WS   ws://$ApiHost`:$Port/stream"
