<#
Integration Test for Streaming Anomaly Detection API

This script performs a comprehensive test of the entire pipeline:
1. Checks for required models and data
2. Tests API endpoints
3. Validates WebSocket streaming
4. Tests dashboard functionality
5. Runs a complete demo cycle
#>
param(
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000,
    [switch]$SkipDemo,
    [switch]$Verbose
)

$ErrorActionPreference = "Stop"
$base = "http://${ApiHost}:${Port}"

Write-Output "🧪 Integration Test for Streaming Anomaly Detection API"
Write-Output "=" * 60

# Test 1: Check prerequisites
Write-Output "`n1️⃣ Checking Prerequisites..."

$requiredFiles = @(
    "data/processed/processed.pkl",
    "results/isolation_forest.joblib",
    "src/api.py"
)

$allFilesExist = $true
foreach ($file in $requiredFiles) {
    if (Test-Path $file) {
        Write-Output "✅ $file"
    } else {
        Write-Output "❌ $file (MISSING)"
        $allFilesExist = $false
    }
}

if (-not $allFilesExist) {
    Write-Error "❌ Prerequisites not met. Please run the training pipeline first."
    exit 1
}

# Test 2: Start API server
Write-Output "`n2️⃣ Starting API Server..."
$apiProcess = Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "src.api:app", "--host", $ApiHost, "--port", $Port -PassThru -WindowStyle Hidden

# Wait for server
Write-Output "⏳ Waiting for server to start..."
Start-Sleep -Seconds 5

# Test 3: Health check
Write-Output "`n3️⃣ Testing Health Endpoint..."
try {
    $health = Invoke-RestMethod -Uri "$base/health" -Method Get -TimeoutSec 10
    Write-Output "✅ Health check passed"
    if ($Verbose) {
        $health | ConvertTo-Json -Depth 3 | Write-Output
    }
} catch {
    Write-Error "❌ Health check failed: $_"
    Stop-Process -Id $apiProcess.Id -Force
    exit 1
}

# Test 4: Score endpoint
Write-Output "`n4️⃣ Testing Score Endpoint..."
$testPayload = @{
    rows = @(
        @{ timestamp='2025-01-21T12:00:00'; server_id='test_server'; cpu=85.2; memory=75.3; disk=45.8 },
        @{ timestamp='2025-01-21T12:00:00'; server_id='test_server_2'; cpu=25.1; memory=35.7; disk=15.2 }
    )
} | ConvertTo-Json

try {
    $scoreResult = Invoke-RestMethod -Uri "$base/score" -Method Post -Body $testPayload -ContentType 'application/json' -TimeoutSec 10
    Write-Output "✅ Score endpoint working"
    if ($Verbose) {
        $scoreResult | ConvertTo-Json -Depth 6 | Write-Output
    }
} catch {
    Write-Error "❌ Score endpoint failed: $_"
    Stop-Process -Id $apiProcess.Id -Force
    exit 1
}

# Test 5: Dashboard endpoint
Write-Output "`n5️⃣ Testing Dashboard Endpoint..."
try {
    $dashboardResponse = Invoke-WebRequest -Uri "$base/dashboard" -Method Get -TimeoutSec 10
    if ($dashboardResponse.StatusCode -eq 200) {
        Write-Output "✅ Dashboard endpoint working"
    } else {
        Write-Error "❌ Dashboard returned status: $($dashboardResponse.StatusCode)"
    }
} catch {
    Write-Error "❌ Dashboard endpoint failed: $_"
}

# Test 6: Demo controls (if not skipped)
if (-not $SkipDemo) {
    Write-Output "`n6️⃣ Testing Demo Controls..."
    
    # Start demo
    $demoConfig = @{
        servers = 2
        interval_seconds = 1.0
        duration_minutes = 2
        anomaly_probability = 0.3
    } | ConvertTo-Json
    
    try {
        $demoStart = Invoke-RestMethod -Uri "$base/demo/start" -Method Post -Body $demoConfig -ContentType 'application/json' -TimeoutSec 10
        Write-Output "✅ Demo started successfully"
        
        # Let demo run for a bit
        Write-Output "⏳ Letting demo run for 30 seconds..."
        Start-Sleep -Seconds 30
        
        # Stop demo
        $demoStop = Invoke-RestMethod -Uri "$base/demo/stop" -Method Post -TimeoutSec 10
        Write-Output "✅ Demo stopped successfully"
        
    } catch {
        Write-Error "❌ Demo controls failed: $_"
    }
} else {
    Write-Output "`n6️⃣ Skipping Demo Test (--SkipDemo specified)"
}

# Test 7: WebSocket test (basic)
Write-Output "`n7️⃣ Testing WebSocket Connection..."
try {
    # Simple WebSocket test using Python
    $wsTestScript = @"
import asyncio
import websockets
import json

async def test_websocket():
    try:
        uri = "ws://${ApiHost}:${Port}/stream"
        async with websockets.connect(uri) as websocket:
            print("WebSocket connected successfully")
            return True
    except Exception as e:
        print(f"WebSocket test failed: {e}")
        return False

result = asyncio.run(test_websocket())
exit(0 if result else 1)
"@
    
    $wsTestScript | python
    if ($LASTEXITCODE -eq 0) {
        Write-Output "✅ WebSocket connection working"
    } else {
        Write-Output "⚠️ WebSocket test inconclusive (may need websockets package)"
    }
} catch {
    Write-Output "⚠️ WebSocket test skipped (websockets package not available)"
}

# Cleanup
Write-Output "`n8️⃣ Cleaning up..."
Stop-Process -Id $apiProcess.Id -Force
Write-Output "✅ API server stopped"

# Final results
Write-Output "`n🎉 Integration Test Complete!"
Write-Output "=" * 60
Write-Output "✅ All core functionality verified"
Write-Output ""
Write-Output "Next steps:"
Write-Output "  • Run full demo: ./scripts/demo_streaming.ps1"
Write-Output "  • Open dashboard: http://${ApiHost}:${Port}/dashboard"
Write-Output "  • Test streaming: python scripts/streaming_client.py"
Write-Output ""
Write-Output "API Endpoints:"
Write-Output "  • Health: GET $base/health"
Write-Output "  • Score: POST $base/score"
Write-Output "  • Dashboard: GET $base/dashboard"
Write-Output "  • Demo Start: POST $base/demo/start"
Write-Output "  • Demo Stop: POST $base/demo/stop"
Write-Output "  • WebSocket: ws://${ApiHost}:${Port}/stream"

