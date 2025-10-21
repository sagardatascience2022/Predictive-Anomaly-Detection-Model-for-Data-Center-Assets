<#
Enhanced Streaming Demo for Anomaly Detection API

This script demonstrates the real-time anomaly detection capabilities:
1. Starts the API server
2. Opens the dashboard in browser
3. Starts a streaming demo
4. Monitors the results

Usage:
  ./demo_streaming_fixed.ps1 -PythonPath 'C:\Python313\python.exe' -ApiHost '127.0.0.1' -Port 8000
#>
param(
    [string]$PythonPath = 'C:\Python313\python.exe',
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000,
    [switch]$SkipBrowser
)

$base = "http://${ApiHost}:${Port}"

Write-Output "=== Real-time Anomaly Detection Streaming Demo ==="
Write-Output "Python: $PythonPath"
Write-Output "API URL: $base"

# Check if models exist
$modelsExist = $true
$requiredFiles = @(
    "data/processed/processed.pkl",
    "results/isolation_forest.joblib"
)

foreach ($file in $requiredFiles) {
    if (-not (Test-Path $file)) {
        Write-Warning "Required model file not found: $file"
        Write-Warning "Please run the training pipeline first: python src/train_and_evaluate.py"
        $modelsExist = $false
    }
}

if (-not $modelsExist) {
    Write-Error "Cannot start demo without trained models. Please train the models first."
    exit 1
}

# Start API server in background
Write-Output "`n1. Starting API server..."
$apiProcess = Start-Process -FilePath $PythonPath -ArgumentList "-m", "uvicorn", "src.api:app", "--host", $ApiHost, "--port", $Port -PassThru -WindowStyle Hidden

# Wait for server to start
Write-Output "Waiting for server to start..."
Start-Sleep -Seconds 3

# Test server health
$maxRetries = 10
$retryCount = 0
do {
    try {
        $health = Invoke-RestMethod -Uri "$base/health" -Method Get -TimeoutSec 2
        Write-Output "✅ Server is healthy: $($health.status)"
        break
    } catch {
        $retryCount++
        if ($retryCount -ge $maxRetries) {
            Write-Error "Failed to start server after $maxRetries attempts"
            Stop-Process -Id $apiProcess.Id -Force
            exit 1
        }
        Write-Output "Waiting for server... (attempt $retryCount/$maxRetries)"
        Start-Sleep -Seconds 2
    }
} while ($retryCount -lt $maxRetries)

# Open dashboard in browser
if (-not $SkipBrowser) {
    Write-Output "`n2. Opening dashboard in browser..."
    Start-Process "http://${ApiHost}:${Port}/dashboard"
    Start-Sleep -Seconds 2
}

# Start streaming demo
Write-Output "`n3. Starting streaming demo..."
$demoConfig = @{
    servers = 5
    interval_seconds = 2.0
    duration_minutes = 10
    anomaly_probability = 0.15
} | ConvertTo-Json

try {
    $demoStart = Invoke-RestMethod -Uri "$base/demo/start" -Method Post -Body $demoConfig -ContentType 'application/json' -TimeoutSec 5
    Write-Output "✅ Demo started successfully"
    Write-Output "Demo config: $($demoStart.config | ConvertTo-Json -Depth 2)"
} catch {
    Write-Error "Failed to start demo: $_"
    Stop-Process -Id $apiProcess.Id -Force
    exit 1
}

Write-Output "`n4. Demo is running! Here's what's happening:"
Write-Output "   📊 Dashboard: http://${ApiHost}:${Port}/dashboard"
Write-Output "   🔄 Generating telemetry for $($demoConfig | ConvertFrom-Json).servers servers"
Write-Output "   ⏱️  Interval: $($demoConfig | ConvertFrom-Json).interval_seconds seconds"
Write-Output "   🚨 Anomaly probability: $($demoConfig | ConvertFrom-Json).anomaly_probability"
Write-Output "   ⏰ Duration: $($demoConfig | ConvertFrom-Json).duration_minutes minutes"

Write-Output "`n5. Monitoring demo progress..."
$startTime = Get-Date
$endTime = $startTime.AddMinutes(10)

while ((Get-Date) -lt $endTime) {
    try {
        $health = Invoke-RestMethod -Uri "$base/health" -Method Get -TimeoutSec 2
        $elapsed = [math]::Round(((Get-Date) - $startTime).TotalSeconds, 0)
        Write-Output "⏱️  Demo running... $elapsed seconds elapsed"
        Start-Sleep -Seconds 10
    } catch {
        Write-Warning "Lost connection to server"
        break
    }
}

# Stop demo
Write-Output "`n6. Stopping demo..."
try {
    $demoStop = Invoke-RestMethod -Uri "$base/demo/stop" -Method Post -TimeoutSec 5
    Write-Output "✅ Demo stopped: $($demoStop.status)"
} catch {
    Write-Warning "Failed to stop demo gracefully: $_"
}

# Stop server
Write-Output "`n7. Stopping API server..."
Stop-Process -Id $apiProcess.Id -Force
Write-Output "✅ Server stopped"

Write-Output "`n=== Demo Complete ==="
Write-Output "The streaming demo has finished. You can:"
Write-Output "  - Run this script again for another demo"
Write-Output "  - Use ./test_api.ps1 -Demo to test individual components"
Write-Output "  - Start the server manually: ./run_api.ps1"
Write-Output "  - Access the dashboard anytime: http://${ApiHost}:${Port}/dashboard"

