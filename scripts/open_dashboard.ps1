<#
Open the Anomaly Detection Dashboard in the default browser.

Usage:
  ./scripts/open_dashboard.ps1 -ApiHost 127.0.0.1 -Port 8000
#>
param(
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000
)

$dashboardUrl = "http://${ApiHost}:${Port}/dashboard"

Write-Output "🚀 Opening Anomaly Detection Dashboard..."
Write-Output "URL: $dashboardUrl"

try {
    Start-Process $dashboardUrl
    Write-Output "✅ Dashboard opened in browser"
    Write-Output ""
    Write-Output "If the dashboard doesn't load:"
    Write-Output "1. Make sure the API server is running: ./scripts/run_api.ps1"
    Write-Output "2. Check the server is healthy: ./scripts/test_api.ps1"
    Write-Output "3. Try the full demo: ./scripts/demo_streaming.ps1"
} catch {
    Write-Error "❌ Failed to open dashboard: $_"
    Write-Output "Please manually navigate to: $dashboardUrl"
}
