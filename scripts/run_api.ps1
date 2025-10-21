<#
Start the FastAPI uvicorn server using the specified Python interpreter.
Usage:
  ./run_api.ps1 -PythonPath 'C:\Python313\python.exe' -ApiHost '127.0.0.1' -Port 8000
#>
param(
    [string]$PythonPath = 'C:\Python313\python.exe',
    [string]$ApiHost = '127.0.0.1',
    [int]$Port = 8000
)

Write-Output "Starting API with Python: $PythonPath"
& "$PythonPath" -m uvicorn src.api:app --host $ApiHost --port $Port
