<#
Run Simple Synthetic Server (No Emoji Version)

This script runs a simple synthetic server that generates telemetry data
and sends it to the anomaly detection API without emoji characters.

Usage:
  ./scripts/run_synthetic_no_emoji.ps1 -ServerId "server_1" -Duration 5 -Interval 1.5
#>
param(
    [string]$ServerId = 'synthetic_server_1',
    [int]$Duration = 5,
    [float]$Interval = 2.0,
    [string]$ApiUrl = 'http://127.0.0.1:8000',
    [float]$AnomalyProb = 0.15
)

Write-Output "Simple Synthetic Server for Anomaly Detection"
Write-Output "=" * 60
Write-Output "Server ID: $ServerId"
Write-Output "Duration: $Duration minutes"
Write-Output "Interval: $Interval seconds"
Write-Output "API URL: $ApiUrl"
Write-Output "Anomaly Probability: $AnomalyProb"
Write-Output ""

# Check if API server is running
Write-Output "Checking API server..."
try {
    $health = Invoke-RestMethod -Uri "$ApiUrl/health" -Method Get -TimeoutSec 5
    Write-Output "API server is healthy: $($health.status)"
} catch {
    Write-Error "API server not responding. Please start the server first:"
    Write-Output "   python start_server.py"
    Write-Output "   or"
    Write-Output "   ./scripts/run_api.ps1"
    exit 1
}

# Run the synthetic server
Write-Output "`nStarting synthetic server..."
Write-Output "Press Ctrl+C to stop the server"
Write-Output ""

try {
    python scripts/simple_synthetic_server_no_emoji.py --server-id $ServerId --duration $Duration --interval $Interval --api-url $ApiUrl --anomaly-prob $AnomalyProb
} catch {
    Write-Output "`nSynthetic server stopped"
}

Write-Output "`nSynthetic server simulation complete!"
Write-Output "Check the dashboard at: $ApiUrl/dashboard"

