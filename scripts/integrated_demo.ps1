<#
Integrated Demo for Real-time Anomaly Detection with Synthetic Servers

This script demonstrates the complete system:
1. Starts the API server
2. Opens the dashboard
3. Shows how to use both basic and synthetic demos
4. Provides real-time monitoring

Usage:
  ./scripts/integrated_demo.ps1 -Duration 10 -Servers 3
#>
param(
    [int]$Duration = 10,
    [int]$Servers = 3,
    [float]$Interval = 2.0,
    [float]$AnomalyRate = 0.15,
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000
)

$base = "http://${ApiHost}:${Port}"

Write-Output "Integrated Real-time Anomaly Detection Demo"
Write-Output "=" * 60
Write-Output "Duration: $Duration minutes"
Write-Output "Servers: $Servers"
Write-Output "Interval: $Interval seconds"
Write-Output "Anomaly Rate: $AnomalyRate"
Write-Output "API URL: $base"
Write-Output ""

# Check if API server is running
Write-Output "Checking API server..."
try {
    $health = Invoke-RestMethod -Uri "$base/health" -Method Get -TimeoutSec 5
    Write-Output "API server is healthy: $($health.status)"
    Write-Output "   Models loaded: $($health.models_loaded | ConvertTo-Json -Compress)"
} catch {
    Write-Error "API server not responding. Please start the server first:"
    Write-Output "   python start_server.py"
    Write-Output "   or"
    Write-Output "   ./scripts/run_api.ps1"
    exit 1
}

# Open dashboard
Write-Output "`nOpening dashboard..."
$dashboardUrl = $base + "/dashboard"
Write-Output "Dashboard URL: $dashboardUrl"
Start-Process $dashboardUrl

Write-Output "`nDashboard Features:"
Write-Output "   • Real-time charts for CPU, Memory, and Anomaly scores"
Write-Output "   • Live metrics showing data points and anomalies"
Write-Output "   • Alert notifications for detected anomalies"
Write-Output "   • Two demo modes:"
Write-Output "     - Basic Demo: Simple telemetry generation"
Write-Output "     - Synthetic Demo: Realistic server simulation"
Write-Output "   • Configurable parameters:"
Write-Output "     - Number of servers"
Write-Output "     - Data interval"
Write-Output "     - Anomaly probability"

Write-Output "`nHow to Use the Dashboard:"
Write-Output "1. Click 'Start Basic Demo' for simple telemetry"
Write-Output "2. Click 'Start Synthetic Demo' for realistic server simulation"
Write-Output "3. Adjust parameters using the controls"
Write-Output "4. Watch real-time anomaly detection in action"
Write-Output "5. Click 'Stop Demo' when finished"

Write-Output "`nAPI Endpoints Available:"
Write-Output "   • GET  $base/health - Health check"
Write-Output "   • POST $base/score - Score telemetry data"
Write-Output "   • POST $base/demo/start - Start basic demo"
Write-Output "   • POST $base/synthetic/start - Start synthetic demo"
Write-Output "   • POST $base/demo/stop - Stop demo"
Write-Output "   • WS   ws://${ApiHost}:${Port}/stream - WebSocket stream"

Write-Output "`nTest the API Programmatically:"
Write-Output "   # Test scoring endpoint"
Write-Output "   ./scripts/test_api.ps1 -Demo -Dashboard"
Write-Output ""
Write-Output "   # Run synthetic server"
Write-Output "   ./scripts/run_synthetic_no_emoji.ps1 -Duration $Duration -Servers $Servers"
Write-Output ""
Write-Output "   # Run integration tests"
Write-Output "   ./scripts/integration_test.ps1"

Write-Output "`nWhat You'll See:"
Write-Output "   • Live charts updating with telemetry data"
Write-Output "   • Anomaly alerts when issues are detected"
Write-Output "   • Real-time scoring with ML models"
Write-Output "   • Multiple server visualization"
Write-Output "   • Ground truth vs ML predictions"

Write-Output "`nIntegration Complete!"
Write-Output "The dashboard should now be open in your browser."
Write-Output "You can start either demo mode and see real-time anomaly detection in action."
Write-Output ""
Write-Output "Press any key to continue..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

Write-Output "`nNext Steps:"
Write-Output "   • Experiment with different anomaly rates"
Write-Output "   • Try different numbers of servers"
Write-Output "   • Compare basic vs synthetic demos"
Write-Output "   • Monitor the WebSocket stream"
Write-Output "   • Test the API endpoints programmatically"
