"""Enhanced REST API with streaming capabilities for real-time anomaly detection.

Endpoints:
- GET /health -> basic health check
- POST /score -> accepts JSON payload with 'rows': list of telemetry rows
- GET /stream -> WebSocket endpoint for real-time streaming
- GET /dashboard -> HTML dashboard for visualization
- POST /demo/start -> start streaming demo
- POST /demo/stop -> stop streaming demo

This API supports both batch scoring and real-time streaming of telemetry data.
"""
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from pathlib import Path
import joblib
import pandas as pd
import numpy as np
import traceback
import asyncio
import json
import threading
import time
from datetime import datetime
import uuid

app = FastAPI(title='Telemetry Anomaly Scoring API')

# Paths (assumes models/scored data already present from pipeline)
BASE = Path(__file__).resolve().parents[1]
PROCESSED = BASE / 'data' / 'processed' / 'processed.pkl'
ISO_MODEL = BASE / 'results' / 'isolation_forest.joblib'
AE_MODEL = BASE / 'results' / 'autoencoder.keras'
SCORED_CSV = BASE / 'results' / 'scored.csv'

# Global state for streaming
active_connections: List[WebSocket] = []
demo_running = False
demo_thread = None


class Row(BaseModel):
    timestamp: str
    server_id: str
    cpu: float
    memory: float
    disk: float


class ScoreRequest(BaseModel):
    rows: List[Row]
    # optional history per server_id
    history: Optional[Dict[str, List[Row]]] = None


class DemoConfig(BaseModel):
    servers: int = 5
    interval_seconds: float = 2.0
    duration_minutes: int = 10
    anomaly_probability: float = 0.1


# Lazy-load resources
_scaler = None
_features = None
_iso = None
_ae = None
_iso_threshold = None


def load_resources():
    global _scaler, _features, _iso, _ae, _iso_threshold
    if _scaler is None:
        if not PROCESSED.exists():
            raise FileNotFoundError(f'Processed file not found at {PROCESSED}')
        data = joblib.load(PROCESSED)
        _scaler = data.get('scaler')
        _features = data.get('features')

    if _iso is None and ISO_MODEL.exists():
        _iso = joblib.load(ISO_MODEL)

    if _ae is None and AE_MODEL.exists():
        try:
            # lazy import of tensorflow/keras
            from tensorflow import keras
            _ae = keras.models.load_model(str(AE_MODEL))
        except Exception:
            _ae = None

    # compute a simple iso threshold from scored.csv if available
    if _iso_threshold is None and SCORED_CSV.exists():
        try:
            df = pd.read_csv(SCORED_CSV)
            if 'iso_score' in df.columns:
                _iso_threshold = float(np.percentile(df['iso_score'].dropna().values, 99))
        except Exception:
            _iso_threshold = None


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['hour'] = df['timestamp'].dt.hour
    df['dayofweek'] = df['timestamp'].dt.dayofweek
    df['day'] = df['timestamp'].dt.day
    return df


def build_features_from_rows(rows: List[Dict[str, Any]], history: Optional[List[Dict[str, Any]]] = None, features_list: Optional[List[str]] = None):
    # rows: list of dicts with timestamp,cpu,memory,disk,server_id
    df = pd.DataFrame(rows)
    df = add_time_features(df)

    # simple lag placeholders: if history provided, compute last values for lags used in preprocessing
    # we'll support lag_1 for cpu/memory/disk as a simple example; if features_list expects more, fill zeros
    for metric in ['cpu', 'memory', 'disk']:
        if history and len(history) > 0:
            # take the most recent prior sample
            last = history[-1]
            df[f'{metric}_lag_1'] = float(last.get(metric, 0.0))
        else:
            df[f'{metric}_lag_1'] = 0.0

    # rolling means/std placeholders (small-window)
    for metric in ['cpu', 'memory', 'disk']:
        df[f'{metric}_roll_mean_4'] = df[metric]
        df[f'{metric}_roll_std_4'] = 0.0

    # Ensure we produce the same feature columns the scaler expects; if missing, add zeros
    if features_list is not None:
        feat_df = pd.DataFrame(columns=features_list)
        for c in features_list:
            if c in df.columns:
                feat_df[c] = df[c]
            else:
                feat_df[c] = 0.0
        return feat_df
    return df


def scale_features(X: pd.DataFrame):
    load_resources()
    global _scaler, _features
    if _scaler is None:
        raise RuntimeError('Scaler not loaded')
    X2 = _scaler.transform(X[_features])
    return X2


@app.get('/')
def root():
    """Root endpoint with API information."""
    return {
        'message': '🚨 Real-time Anomaly Detection API',
        'version': '1.0.0',
        'description': 'Predictive anomaly detection for data center assets',
        'endpoints': {
            'health': 'GET /health',
            'score': 'POST /score',
            'dashboard': 'GET /dashboard',
            'demo_start': 'POST /demo/start',
            'demo_stop': 'POST /demo/stop',
            'stream': 'WS /stream'
        },
        'documentation': '/docs',
        'dashboard': '/dashboard'
    }


@app.get('/health')
def health():
    try:
        load_resources()
        return {'status': 'ok', 'models_loaded': {'isolation_forest': _iso is not None, 'autoencoder': _ae is not None}}
    except Exception as e:
        return {'status': 'error', 'reason': str(e)}


@app.post('/score')
def score(req: ScoreRequest):
    try:
        load_resources()
        rows = [r.dict() for r in req.rows]
        out = []
        for r in rows:
            server_hist = None
            if req.history and r['server_id'] in req.history:
                server_hist = [h.dict() for h in req.history[r['server_id']]]

            feat_df = build_features_from_rows([r], history=server_hist, features_list=_features)
            X = scale_features(feat_df)

            rec = {'server_id': r['server_id'], 'timestamp': r['timestamp'], 'cpu': r['cpu'], 'memory': r['memory'], 'disk': r['disk']}
            if _iso is not None:
                iso_score = -_iso.score_samples(X)[0]
                rec['iso_score'] = float(iso_score)
                rec['iso_anomaly'] = bool(_iso_threshold is not None and iso_score > _iso_threshold)
            else:
                rec['iso_score'] = None
                rec['iso_anomaly'] = None

            if _ae is not None:
                try:
                    recon = _ae.predict(X)
                    ae_mse = float(np.mean(np.square(X - recon), axis=1)[0])
                    rec['ae_score'] = ae_mse
                except Exception:
                    rec['ae_score'] = None
            else:
                rec['ae_score'] = None

            out.append(rec)
        return {'results': out}
    except Exception as e:
        traceback_str = traceback.format_exc()
        raise HTTPException(status_code=500, detail=str(e) + '\n' + traceback_str)


@app.websocket("/stream")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        active_connections.remove(websocket)


async def broadcast_to_connections(message: dict):
    """Broadcast message to all active WebSocket connections."""
    if not active_connections:
        return
    
    disconnected = []
    for connection in active_connections:
        try:
            await connection.send_text(json.dumps(message))
        except:
            disconnected.append(connection)
    
    # Remove disconnected connections
    for conn in disconnected:
        if conn in active_connections:
            active_connections.remove(conn)


def generate_telemetry_data(server_id: str, base_time: datetime, anomaly_prob: float = 0.1) -> dict:
    """Generate realistic telemetry data with optional anomalies."""
    import random
    
    # Base patterns
    hour = base_time.hour
    day_of_week = base_time.weekday()
    
    # Daily pattern: higher during business hours
    daily_factor = 1.0 + 0.3 * np.sin(2 * np.pi * hour / 24)
    
    # Weekly pattern: lower on weekends
    weekly_factor = 0.7 if day_of_week >= 5 else 1.0
    
    # Base values with some randomness
    cpu_base = 30 + random.uniform(-10, 10) * daily_factor * weekly_factor
    memory_base = 40 + random.uniform(-5, 5) * daily_factor
    disk_base = 5 + random.uniform(-2, 2)
    
    # Add noise
    cpu = max(0, min(100, cpu_base + random.gauss(0, 5)))
    memory = max(0, min(100, memory_base + random.gauss(0, 3)))
    disk = max(0, disk_base + random.gauss(0, 2))
    
    # Inject anomalies
    is_anomaly = random.random() < anomaly_prob
    if is_anomaly:
        anomaly_type = random.choice(['cpu_spike', 'memory_leak', 'disk_full', 'correlated'])
        if anomaly_type == 'cpu_spike':
            cpu = min(100, cpu + random.uniform(30, 60))
        elif anomaly_type == 'memory_leak':
            memory = min(100, memory + random.uniform(20, 40))
        elif anomaly_type == 'disk_full':
            disk = min(100, disk + random.uniform(50, 80))
        elif anomaly_type == 'correlated':
            cpu = min(100, cpu + random.uniform(20, 40))
            memory = min(100, memory + random.uniform(15, 30))
    else:
        anomaly_type = 'normal'
    
    return {
        'timestamp': base_time.isoformat(),
        'server_id': server_id,
        'cpu': round(cpu, 2),
        'memory': round(memory, 2),
        'disk': round(disk, 2),
        'is_anomaly': is_anomaly,
        'anomaly_type': anomaly_type
    }


def generate_synthetic_telemetry(server_id: str, base_time: datetime, anomaly_prob: float, characteristics: dict) -> dict:
    """Generate realistic synthetic telemetry data with seasonal patterns."""
    import random
    import math
    
    # Time-based patterns
    hour = base_time.hour
    day_of_week = base_time.weekday()
    
    # Daily pattern: higher during business hours (9-17)
    daily_factor = 1.0 + 0.4 * math.sin(2 * math.pi * hour / 24 - math.pi/2)
    
    # Weekly pattern: lower on weekends
    weekly_factor = 0.7 if day_of_week >= 5 else 1.0
    
    # Generate base metrics with realistic patterns
    cpu = characteristics['cpu_base'] + random.gauss(0, 5) * daily_factor * weekly_factor
    memory = characteristics['memory_base'] + random.gauss(0, 3) * daily_factor
    disk = characteristics['disk_base'] + random.gauss(0, 2)
    
    # Add bursty behavior
    if random.random() < 0.1:  # 10% chance of burst
        cpu += random.uniform(20, 40)
        memory += random.uniform(10, 20)
    
    # Clamp values to realistic ranges
    cpu = max(0, min(100, cpu))
    memory = max(0, min(100, memory))
    disk = max(0, min(100, disk))
    
    # Inject anomalies
    is_anomaly = random.random() < anomaly_prob
    anomaly_type = 'normal'
    
    if is_anomaly:
        anomaly_type = random.choice(['cpu_spike', 'memory_leak', 'disk_full', 'correlated'])
        
        if anomaly_type == 'cpu_spike':
            cpu = min(100, cpu + random.uniform(30, 60))
        elif anomaly_type == 'memory_leak':
            memory = min(100, memory + random.uniform(20, 40))
        elif anomaly_type == 'disk_full':
            disk = min(100, disk + random.uniform(50, 80))
        elif anomaly_type == 'correlated':
            cpu = min(100, cpu + random.uniform(20, 40))
            memory = min(100, memory + random.uniform(15, 30))
            disk = min(100, disk + random.uniform(10, 25))
    
    return {
        'timestamp': base_time.isoformat(),
        'server_id': server_id,
        'cpu': round(cpu, 2),
        'memory': round(memory, 2),
        'disk': round(disk, 2),
        'is_anomaly': is_anomaly,
        'anomaly_type': anomaly_type
    }


def demo_worker(config: DemoConfig):
    """Background worker that generates and scores telemetry data."""
    global demo_running
    
    start_time = time.time()
    end_time = start_time + (config.duration_minutes * 60)
    
    # Server history for lag features
    server_histories = {f'server_{i+1}': [] for i in range(config.servers)}
    
    while demo_running and time.time() < end_time:
        current_time = datetime.now()
        
        # Generate telemetry for all servers
        for server_id in [f'server_{i+1}' for i in range(config.servers)]:
            # Generate new telemetry
            telemetry = generate_telemetry_data(server_id, current_time, config.anomaly_probability)
            
            # Score the telemetry
            try:
                load_resources()
                server_hist = server_histories[server_id]
                
                # Build features
                feat_df = build_features_from_rows([telemetry], history=server_hist, features_list=_features)
                X = scale_features(feat_df)
                
                # Score with models
                result = {
                    'timestamp': telemetry['timestamp'],
                    'server_id': telemetry['server_id'],
                    'cpu': telemetry['cpu'],
                    'memory': telemetry['memory'],
                    'disk': telemetry['disk'],
                    'is_anomaly': telemetry['is_anomaly'],
                    'anomaly_type': telemetry['anomaly_type']
                }
                
                if _iso is not None:
                    iso_score = -_iso.score_samples(X)[0]
                    result['iso_score'] = float(iso_score)
                    result['iso_anomaly'] = bool(_iso_threshold is not None and iso_score > _iso_threshold)
                else:
                    result['iso_score'] = None
                    result['iso_anomaly'] = None
                
                if _ae is not None:
                    try:
                        recon = _ae.predict(X)
                        ae_mse = float(np.mean(np.square(X - recon), axis=1)[0])
                        result['ae_score'] = ae_mse
                    except Exception:
                        result['ae_score'] = None
                else:
                    result['ae_score'] = None
                
                # Update server history (keep last 10 points)
                server_histories[server_id].append(telemetry)
                if len(server_histories[server_id]) > 10:
                    server_histories[server_id] = server_histories[server_id][-10:]
                
                # Broadcast to WebSocket connections
                asyncio.run(broadcast_to_connections(result))
                
            except Exception as e:
                print(f"Error processing telemetry: {e}")
        
        time.sleep(config.interval_seconds)
    
    demo_running = False


def synthetic_worker(config: DemoConfig):
    """Background worker that runs synthetic servers and scores telemetry data."""
    global demo_running
    
    start_time = time.time()
    end_time = start_time + (config.duration_minutes * 60)
    
    # Server history for lag features
    server_histories = {f'synthetic_server_{i+1}': [] for i in range(config.servers)}
    
    # Initialize synthetic server characteristics
    server_characteristics = {}
    for i in range(config.servers):
        server_id = f'synthetic_server_{i+1}'
        server_characteristics[server_id] = {
            'cpu_base': random.uniform(20, 40),
            'memory_base': random.uniform(30, 50),
            'disk_base': random.uniform(5, 15)
        }
    
    while demo_running and time.time() < end_time:
        current_time = datetime.now()
        
        # Generate telemetry for all synthetic servers
        for server_id in [f'synthetic_server_{i+1}' for i in range(config.servers)]:
            # Generate realistic telemetry with seasonal patterns
            telemetry = generate_synthetic_telemetry(
                server_id, current_time, config.anomaly_probability, 
                server_characteristics[server_id]
            )
            
            # Score the telemetry
            try:
                load_resources()
                server_hist = server_histories[server_id]
                
                # Build features
                feat_df = build_features_from_rows([telemetry], history=server_hist, features_list=_features)
                X = scale_features(feat_df)
                
                # Score with models
                result = {
                    'timestamp': telemetry['timestamp'],
                    'server_id': telemetry['server_id'],
                    'cpu': telemetry['cpu'],
                    'memory': telemetry['memory'],
                    'disk': telemetry['disk'],
                    'is_anomaly': telemetry['is_anomaly'],
                    'anomaly_type': telemetry['anomaly_type']
                }
                
                if _iso is not None:
                    iso_score = -_iso.score_samples(X)[0]
                    result['iso_score'] = float(iso_score)
                    result['iso_anomaly'] = bool(_iso_threshold is not None and iso_score > _iso_threshold)
                else:
                    result['iso_score'] = None
                    result['iso_anomaly'] = None
                
                if _ae is not None:
                    try:
                        recon = _ae.predict(X)
                        ae_mse = float(np.mean(np.square(X - recon), axis=1)[0])
                        result['ae_score'] = ae_mse
                    except Exception:
                        result['ae_score'] = None
                else:
                    result['ae_score'] = None
                
                # Update server history (keep last 10 points)
                server_histories[server_id].append(telemetry)
                if len(server_histories[server_id]) > 10:
                    server_histories[server_id] = server_histories[server_id][-10:]
                
                # Broadcast to WebSocket connections
                asyncio.run(broadcast_to_connections(result))
                
            except Exception as e:
                print(f"Error processing synthetic telemetry: {e}")
        
        time.sleep(config.interval_seconds)
    
    demo_running = False


@app.post("/demo/start")
async def start_demo(config: DemoConfig):
    """Start the streaming demo."""
    global demo_running, demo_thread
    
    if demo_running:
        return {"status": "error", "message": "Demo already running"}
    
    demo_running = True
    demo_thread = threading.Thread(target=demo_worker, args=(config,))
    demo_thread.daemon = True
    demo_thread.start()
    
    return {"status": "started", "config": config.dict()}


@app.post("/synthetic/start")
async def start_synthetic_demo(config: DemoConfig):
    """Start synthetic server demo."""
    global demo_running, demo_thread
    
    if demo_running:
        return {"status": "error", "message": "Demo already running"}
    
    demo_running = True
    demo_thread = threading.Thread(target=synthetic_worker, args=(config,))
    demo_thread.daemon = True
    demo_thread.start()
    
    return {"status": "started", "config": config.dict(), "type": "synthetic"}


@app.post("/demo/stop")
async def stop_demo():
    """Stop the streaming demo."""
    global demo_running
    
    demo_running = False
    return {"status": "stopped"}


@app.get("/dashboard")
async def get_dashboard():
    """Return HTML dashboard for real-time visualization."""
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Real-time Anomaly Detection Dashboard</title>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <style>
            body { font-family: Arial, sans-serif; margin: 20px; background-color: #f5f5f5; }
            .container { max-width: 1200px; margin: 0 auto; }
            .header { background: #2c3e50; color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }
            .controls { background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .chart-container { background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .status { padding: 10px; border-radius: 4px; margin: 10px 0; }
            .status.connected { background: #d4edda; color: #155724; border: 1px solid #c3e6cb; }
            .status.disconnected { background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
            .anomaly-alert { background: #fff3cd; color: #856404; border: 1px solid #ffeaa7; padding: 10px; border-radius: 4px; margin: 5px 0; }
            button { background: #007bff; color: white; border: none; padding: 10px 20px; border-radius: 4px; cursor: pointer; margin: 5px; }
            button:hover { background: #0056b3; }
            button:disabled { background: #6c757d; cursor: not-allowed; }
            .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }
            .metric-card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .metric-value { font-size: 24px; font-weight: bold; color: #2c3e50; }
            .metric-label { color: #6c757d; font-size: 14px; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🚨 Real-time Anomaly Detection Dashboard</h1>
                <p>Monitor server telemetry and detect anomalies in real-time</p>
            </div>
            
            <div class="controls">
                <h3>Demo Controls</h3>
                <div style="margin-bottom: 15px;">
                    <button onclick="startDemo()" id="startBtn">Start Basic Demo</button>
                    <button onclick="startSyntheticDemo()" id="startSyntheticBtn">Start Synthetic Demo</button>
                    <button onclick="stopDemo()" id="stopBtn" disabled>Stop Demo</button>
                </div>
                <div style="margin-bottom: 15px;">
                    <label>Servers: <input type="number" id="serverCount" value="3" min="1" max="10" style="width: 60px;"></label>
                    <label>Interval (s): <input type="number" id="interval" value="2" min="0.5" max="10" step="0.5" style="width: 60px;"></label>
                    <label>Anomaly Rate: <input type="number" id="anomalyRate" value="0.15" min="0" max="1" step="0.05" style="width: 60px;"></label>
                </div>
                <div id="status" class="status disconnected">Disconnected</div>
            </div>
            
            <div class="metrics">
                <div class="metric-card">
                    <div class="metric-value" id="totalPoints">0</div>
                    <div class="metric-label">Total Data Points</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value" id="anomalies">0</div>
                    <div class="metric-label">Anomalies Detected</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value" id="servers">0</div>
                    <div class="metric-label">Active Servers</div>
                </div>
            </div>
            
            <div class="chart-container">
                <h3>CPU Usage Over Time</h3>
                <canvas id="cpuChart" width="400" height="200"></canvas>
            </div>
            
            <div class="chart-container">
                <h3>Memory Usage Over Time</h3>
                <canvas id="memoryChart" width="400" height="200"></canvas>
            </div>
            
            <div class="chart-container">
                <h3>Anomaly Scores</h3>
                <canvas id="anomalyChart" width="400" height="200"></canvas>
            </div>
            
            <div id="alerts" class="chart-container">
                <h3>Recent Alerts</h3>
                <div id="alertList"></div>
            </div>
        </div>
        
        <script>
            let ws = null;
            let charts = {};
            let dataPoints = 0;
            let anomalyCount = 0;
            let activeServers = new Set();
            let maxDataPoints = 50;
            
            // Initialize charts
            function initCharts() {
                const chartOptions = {
                    responsive: true,
                    scales: {
                        x: { type: 'time', time: { parser: 'YYYY-MM-DDTHH:mm:ss' } },
                        y: { beginAtZero: true, max: 100 }
                    },
                    plugins: {
                        legend: { display: true }
                    }
                };
                
                // CPU Chart
                charts.cpu = new Chart(document.getElementById('cpuChart'), {
                    type: 'line',
                    data: { datasets: [] },
                    options: { ...chartOptions, scales: { ...chartOptions.scales, y: { ...chartOptions.scales.y, title: { display: true, text: 'CPU %' } } } }
                });
                
                // Memory Chart
                charts.memory = new Chart(document.getElementById('memoryChart'), {
                    type: 'line',
                    data: { datasets: [] },
                    options: { ...chartOptions, scales: { ...chartOptions.scales, y: { ...chartOptions.scales.y, title: { display: true, text: 'Memory %' } } } }
                });
                
                // Anomaly Chart
                charts.anomaly = new Chart(document.getElementById('anomalyChart'), {
                    type: 'line',
                    data: { datasets: [] },
                    options: { 
                        ...chartOptions, 
                        scales: { 
                            ...chartOptions.scales, 
                            y: { ...chartOptions.scales.y, max: null, title: { display: true, text: 'Anomaly Score' } } 
                        } 
                    }
                });
            }
            
            function connectWebSocket() {
                const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
                const wsUrl = `${protocol}//${window.location.host}/stream`;
                
                ws = new WebSocket(wsUrl);
                
                ws.onopen = function() {
                    document.getElementById('status').textContent = 'Connected';
                    document.getElementById('status').className = 'status connected';
                };
                
                ws.onmessage = function(event) {
                    const data = JSON.parse(event.data);
                    updateDashboard(data);
                };
                
                ws.onclose = function() {
                    document.getElementById('status').textContent = 'Disconnected';
                    document.getElementById('status').className = 'status disconnected';
                };
            }
            
            function updateDashboard(data) {
                dataPoints++;
                activeServers.add(data.server_id);
                
                if (data.iso_anomaly || data.ae_score > 0.1) {
                    anomalyCount++;
                    addAlert(data);
                }
                
                // Update metrics
                document.getElementById('totalPoints').textContent = dataPoints;
                document.getElementById('anomalies').textContent = anomalyCount;
                document.getElementById('servers').textContent = activeServers.size;
                
                // Update charts
                updateChart('cpu', data.timestamp, data.cpu, data.server_id);
                updateChart('memory', data.timestamp, data.memory, data.server_id);
                updateChart('anomaly', data.timestamp, data.iso_score || 0, data.server_id);
            }
            
            function updateChart(chartName, timestamp, value, serverId) {
                const chart = charts[chartName];
                let dataset = chart.data.datasets.find(ds => ds.label === serverId);
                
                if (!dataset) {
                    const colors = ['#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF', '#FF9F40'];
                    const colorIndex = chart.data.datasets.length % colors.length;
                    dataset = {
                        label: serverId,
                        data: [],
                        borderColor: colors[colorIndex],
                        backgroundColor: colors[colorIndex] + '20',
                        fill: false,
                        tension: 0.1
                    };
                    chart.data.datasets.push(dataset);
                }
                
                dataset.data.push({ x: timestamp, y: value });
                
                // Keep only last maxDataPoints
                if (dataset.data.length > maxDataPoints) {
                    dataset.data = dataset.data.slice(-maxDataPoints);
                }
                
                chart.update('none');
            }
            
            function addAlert(data) {
                const alertDiv = document.createElement('div');
                alertDiv.className = 'anomaly-alert';
                alertDiv.innerHTML = `
                    <strong>🚨 Anomaly Detected</strong><br>
                    Server: ${data.server_id} | Time: ${new Date(data.timestamp).toLocaleString()}<br>
                    CPU: ${data.cpu}% | Memory: ${data.memory}% | Disk: ${data.disk}%<br>
                    ISO Score: ${data.iso_score?.toFixed(3) || 'N/A'} | AE Score: ${data.ae_score?.toFixed(3) || 'N/A'}
                `;
                
                const alertList = document.getElementById('alertList');
                alertList.insertBefore(alertDiv, alertList.firstChild);
                
                // Keep only last 10 alerts
                while (alertList.children.length > 10) {
                    alertList.removeChild(alertList.lastChild);
                }
            }
            
            async function startDemo() {
                try {
                    const config = {
                        servers: parseInt(document.getElementById('serverCount').value),
                        interval_seconds: parseFloat(document.getElementById('interval').value),
                        duration_minutes: 10,
                        anomaly_probability: parseFloat(document.getElementById('anomalyRate').value)
                    };
                    
                    const response = await fetch('/demo/start', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(config)
                    });
                    
                    const result = await response.json();
                    if (result.status === 'started') {
                        document.getElementById('startBtn').disabled = true;
                        document.getElementById('startSyntheticBtn').disabled = true;
                        document.getElementById('stopBtn').disabled = false;
                    }
                } catch (error) {
                    console.error('Error starting demo:', error);
                }
            }
            
            async function startSyntheticDemo() {
                try {
                    const config = {
                        servers: parseInt(document.getElementById('serverCount').value),
                        interval_seconds: parseFloat(document.getElementById('interval').value),
                        duration_minutes: 10,
                        anomaly_probability: parseFloat(document.getElementById('anomalyRate').value)
                    };
                    
                    const response = await fetch('/synthetic/start', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(config)
                    });
                    
                    const result = await response.json();
                    if (result.status === 'started') {
                        document.getElementById('startBtn').disabled = true;
                        document.getElementById('startSyntheticBtn').disabled = true;
                        document.getElementById('stopBtn').disabled = false;
                    }
                } catch (error) {
                    console.error('Error starting synthetic demo:', error);
                }
            }
            
            async function stopDemo() {
                try {
                    await fetch('/demo/stop', { method: 'POST' });
                    document.getElementById('startBtn').disabled = false;
                    document.getElementById('startSyntheticBtn').disabled = false;
                    document.getElementById('stopBtn').disabled = true;
                } catch (error) {
                    console.error('Error stopping demo:', error);
                }
            }
            
            // Initialize
            initCharts();
            connectWebSocket();
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


if __name__ == '__main__':
    import uvicorn
    uvicorn.run('src.api:app', host='0.0.0.0', port=8000, reload=False)
