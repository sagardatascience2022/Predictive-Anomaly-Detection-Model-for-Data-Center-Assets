#!/usr/bin/env python3
"""
Synthetic Server for Real-time Telemetry Generation

This script simulates a data center server that generates realistic telemetry data
and sends it to the anomaly detection API in real-time.

Features:
- Realistic CPU, Memory, and Disk usage patterns
- Daily and weekly seasonality
- Configurable anomaly injection
- Multiple server simulation
- Real-time streaming to API
"""

import asyncio
import aiohttp
import json
import random
import time
import argparse
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import numpy as np
import math


class SyntheticServer:
    def __init__(self, server_id: str, api_url: str = "http://127.0.0.1:8000"):
        self.server_id = server_id
        self.api_url = api_url
        self.session: Optional[aiohttp.ClientSession] = None
        
        # Server characteristics
        self.cpu_base = random.uniform(20, 40)
        self.memory_base = random.uniform(30, 50)
        self.disk_base = random.uniform(5, 15)
        
        # Anomaly injection settings
        self.anomaly_probability = 0.1
        self.anomaly_types = ['cpu_spike', 'memory_leak', 'disk_full', 'correlated']
        
        # State tracking
        self.current_time = datetime.now()
        self.data_points_sent = 0
        self.anomalies_injected = 0
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    def generate_realistic_telemetry(self) -> Dict:
        """Generate realistic telemetry data with seasonal patterns."""
        # Time-based patterns
        hour = self.current_time.hour
        day_of_week = self.current_time.weekday()
        
        # Daily pattern: higher during business hours (9-17)
        daily_factor = 1.0 + 0.4 * math.sin(2 * math.pi * hour / 24 - math.pi/2)
        
        # Weekly pattern: lower on weekends
        weekly_factor = 0.7 if day_of_week >= 5 else 1.0
        
        # Generate base metrics with realistic patterns
        cpu = self.cpu_base + random.gauss(0, 5) * daily_factor * weekly_factor
        memory = self.memory_base + random.gauss(0, 3) * daily_factor
        disk = self.disk_base + random.gauss(0, 2)
        
        # Add some bursty behavior
        if random.random() < 0.1:  # 10% chance of burst
            cpu += random.uniform(20, 40)
            memory += random.uniform(10, 20)
        
        # Clamp values to realistic ranges
        cpu = max(0, min(100, cpu))
        memory = max(0, min(100, memory))
        disk = max(0, min(100, disk))
        
        # Inject anomalies
        is_anomaly = random.random() < self.anomaly_probability
        anomaly_type = 'normal'
        
        if is_anomaly:
            anomaly_type = random.choice(self.anomaly_types)
            self.anomalies_injected += 1
            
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
            'timestamp': self.current_time.isoformat(),
            'server_id': self.server_id,
            'cpu': round(cpu, 2),
            'memory': round(memory, 2),
            'disk': round(disk, 2),
            'is_anomaly': is_anomaly,
            'anomaly_type': anomaly_type
        }
    
    async def send_telemetry(self, telemetry: Dict) -> bool:
        """Send telemetry data to the API."""
        try:
            payload = {'rows': [telemetry]}
            async with self.session.post(
                f"{self.api_url}/score",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=5)
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    if result.get('results'):
                        score_data = result['results'][0]
                        return score_data.get('iso_anomaly', False)
                return False
        except Exception as e:
            print(f"❌ Error sending telemetry: {e}")
            return False
    
    async def run_server(self, duration_minutes: int = 10, interval_seconds: float = 2.0):
        """Run the synthetic server for specified duration."""
        print(f"🚀 Starting synthetic server: {self.server_id}")
        print(f"📊 Duration: {duration_minutes} minutes")
        print(f"⏱️  Interval: {interval_seconds} seconds")
        print(f"🎯 Anomaly probability: {self.anomaly_probability}")
        print("=" * 60)
        
        start_time = time.time()
        end_time = start_time + (duration_minutes * 60)
        
        while time.time() < end_time:
            # Generate telemetry
            telemetry = self.generate_realistic_telemetry()
            self.current_time = datetime.now()
            
            # Send to API
            anomaly_detected = await self.send_telemetry(telemetry)
            self.data_points_sent += 1
            
            # Display status
            status = "🚨 ANOMALY" if anomaly_detected else "✅ Normal"
            print(f"{status} | {self.server_id} | "
                  f"CPU: {telemetry['cpu']:5.1f}% | "
                  f"Memory: {telemetry['memory']:5.1f}% | "
                  f"Disk: {telemetry['disk']:5.1f}% | "
                  f"Points: {self.data_points_sent}")
            
            if telemetry['is_anomaly']:
                print(f"   🔍 Ground Truth: {telemetry['anomaly_type']}")
            
            # Wait for next interval
            await asyncio.sleep(interval_seconds)
        
        # Final statistics
        elapsed = time.time() - start_time
        print("\n" + "=" * 60)
        print(f"📊 Server {self.server_id} Statistics:")
        print(f"   ⏱️  Runtime: {elapsed:.1f} seconds")
        print(f"   📈 Data points sent: {self.data_points_sent}")
        print(f"   🚨 Anomalies injected: {self.anomalies_injected}")
        print(f"   📊 Anomaly rate: {(self.anomalies_injected/self.data_points_sent)*100:.1f}%")


async def run_multiple_servers(server_count: int = 3, duration_minutes: int = 10, 
                              interval_seconds: float = 2.0, api_url: str = "http://127.0.0.1:8000"):
    """Run multiple synthetic servers concurrently."""
    print(f"🏢 Starting {server_count} synthetic servers")
    print(f"🌐 API URL: {api_url}")
    print("=" * 60)
    
    servers = []
    for i in range(server_count):
        server_id = f"synthetic_server_{i+1}"
        server = SyntheticServer(server_id, api_url)
        servers.append(server)
    
    # Run all servers concurrently
    async with aiohttp.ClientSession() as session:
        tasks = []
        for server in servers:
            server.session = session
            task = asyncio.create_task(
                server.run_server(duration_minutes, interval_seconds)
            )
            tasks.append(task)
        
        # Wait for all servers to complete
        await asyncio.gather(*tasks)


def main():
    parser = argparse.ArgumentParser(description='Synthetic Server for Telemetry Generation')
    parser.add_argument('--servers', type=int, default=3, help='Number of servers to simulate')
    parser.add_argument('--duration', type=int, default=10, help='Duration in minutes')
    parser.add_argument('--interval', type=float, default=2.0, help='Interval between data points (seconds)')
    parser.add_argument('--api-url', default='http://127.0.0.1:8000', help='API URL')
    parser.add_argument('--anomaly-prob', type=float, default=0.15, help='Anomaly probability')
    
    args = parser.parse_args()
    
    # Set global anomaly probability
    SyntheticServer.anomaly_probability = args.anomaly_prob
    
    print("🔬 Synthetic Server for Anomaly Detection Testing")
    print("=" * 60)
    
    try:
        asyncio.run(run_multiple_servers(
            server_count=args.servers,
            duration_minutes=args.duration,
            interval_seconds=args.interval,
            api_url=args.api_url
        ))
    except KeyboardInterrupt:
        print("\n👋 Synthetic servers stopped by user")
    except Exception as e:
        print(f"❌ Error: {e}")


if __name__ == "__main__":
    main()

