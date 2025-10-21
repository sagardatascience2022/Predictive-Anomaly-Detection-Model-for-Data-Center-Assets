<#
Run Synthetic Server for Telemetry Generation

This script runs the synthetic server that generates realistic telemetry data
and sends it to the anomaly detection API in real-time.

Usage:
  ./scripts/run_synthetic_server.ps1 -Servers 3 -Duration 10 -Interval 2.0
#>
param(
    [int]$Servers = 3,
    [int]$Duration = 10,
    [float]$Interval = 2.0,
    [string]$ApiUrl = 'http://127.0.0.1:8000',
    [float]$AnomalyProb = 0.15
)

Write-Output "🔬 Synthetic Server for Anomaly Detection Testing"
Write-Output "=" * 60
Write-Output "Servers: $Servers"
Write-Output "Duration: $Duration minutes"
Write-Output "Interval: $Interval seconds"
Write-Output "API URL: $ApiUrl"
Write-Output "Anomaly Probability: $AnomalyProb"
Write-Output ""

# Check if API server is running
Write-Output "🔍 Checking API server..."
try {
    $health = Invoke-RestMethod -Uri "$ApiUrl/health" -Method Get -TimeoutSec 5
    Write-Output "✅ API server is healthy: $($health.status)"
} catch {
    Write-Error "❌ API server not responding. Please start the server first:"
    Write-Output "   python start_server.py"
    Write-Output "   or"
    Write-Output "   ./scripts/run_api.ps1"
    exit 1
}

# Run the synthetic server
Write-Output "`n🚀 Starting synthetic servers..."
try {
    python scripts/synthetic_server.py --servers $Servers --duration $Duration --interval $Interval --api-url $ApiUrl --anomaly-prob $AnomalyProb
} catch {
    Write-Error "❌ Failed to run synthetic server: $_"
    exit 1
}

Write-Output "`n✅ Synthetic server simulation complete!"
Write-Output "Check the dashboard at: $ApiUrl/dashboard"

