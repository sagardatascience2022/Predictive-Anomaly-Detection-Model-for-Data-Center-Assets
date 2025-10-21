param(
    [string]$PythonPath = 'C:\Python313\python.exe',
    [string]$Host = '127.0.0.1',
    [int]$Port = 8501
)

Write-Output "Starting Streamlit with Python: $PythonPath"
& "$PythonPath" -m streamlit run src/streamlit_app.py --server.address $Host --server.port $Port
