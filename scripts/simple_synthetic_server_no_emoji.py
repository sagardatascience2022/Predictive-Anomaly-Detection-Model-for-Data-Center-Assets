#!/usr/bin/env python3
"""
Simple Synthetic Server for Telemetry Generation (No Emoji Version)

A simplified version that generates telemetry data and sends it to the API
without requiring asyncio and without emoji characters for Windows compatibility.
"""

import requests
import json
import random
import time
import argparse
from datetime import datetime
import math


class SimpleSyntheticServer:
    def __init__(self, server_id: str, api_url: str = "http://127.0.0.1:8000"):
        self.server_id = server_id
        self.api_url = api_url
        self.session = requests.Session()
        
        # Server characteristics
        self.cpu_base = random.uniform(20, 40)
        self.memory_base = random.uniform(30, 50)
        self.disk_base = random.uniform(5, 15)
        
        # Anomaly injection settings
        self.anomaly_probability = 0.15
        self.anomaly_types = ['cpu_spike', 'memory_leak', 'disk_full', 'correlated']
        
        # State tracking
        self.data_points_sent = 0
        self.anomalies_injected = 0
        
    def generate_telemetry(self) -> dict:
        """Generate realistic telemetry data."""
        current_time = datetime.now()
        hour = current_time.hour
        day_of_week = current_time.weekday()
        
        # Daily pattern: higher during business hours
        daily_factor = 1.0 + 0.4 * math.sin(2 * math.pi * hour / 24 - math.pi/2)
        
        # Weekly pattern: lower on weekends
        weekly_factor = 0.7 if day_of_week >= 5 else 1.0
        
        # Generate base metrics
        cpu = self.cpu_base + random.gauss(0, 5) * daily_factor * weekly_factor
        memory = self.memory_base + random.gauss(0, 3) * daily_factor
        disk = self.disk_base + random.gauss(0, 2)
        
        # Add bursty behavior
        if random.random() < 0.1:
            cpu += random.uniform(20, 40)
            memory += random.uniform(10, 20)
        
        # Clamp values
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
            'timestamp': current_time.isoformat(),
            'server_id': self.server_id,
            'cpu': round(cpu, 2),
            'memory': round(memory, 2),
            'disk': round(disk, 2),
            'is_anomaly': is_anomaly,
            'anomaly_type': anomaly_type
        }
    
    def send_telemetry(self, telemetry: dict) -> bool:
        """Send telemetry to API and return if anomaly was detected."""
        try:
            payload = {'rows': [telemetry]}
            response = self.session.post(
                f"{self.api_url}/score",
                json=payload,
                timeout=5
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get('results'):
                    return result['results'][0].get('iso_anomaly', False)
            return False
        except Exception as e:
            print(f"ERROR: Error sending telemetry: {e}")
            return False
    
    def run_server(self, duration_minutes: int = 10, interval_seconds: float = 2.0):
        """Run the synthetic server."""
        print(f"Starting synthetic server: {self.server_id}")
        print(f"Duration: {duration_minutes} minutes")
        print(f"Interval: {interval_seconds} seconds")
        print(f"Anomaly probability: {self.anomaly_probability}")
        print("=" * 60)
        
        start_time = time.time()
        end_time = start_time + (duration_minutes * 60)
        
        try:
            while time.time() < end_time:
                # Generate and send telemetry
                telemetry = self.generate_telemetry()
                anomaly_detected = self.send_telemetry(telemetry)
                self.data_points_sent += 1
                
                # Display status
                status = "ANOMALY" if anomaly_detected else "Normal"
                print(f"{status:8} | {self.server_id} | "
                      f"CPU: {telemetry['cpu']:5.1f}% | "
                      f"Memory: {telemetry['memory']:5.1f}% | "
                      f"Disk: {telemetry['disk']:5.1f}% | "
                      f"Points: {self.data_points_sent}")
                
                if telemetry['is_anomaly']:
                    print(f"         Ground Truth: {telemetry['anomaly_type']}")
                
                time.sleep(interval_seconds)
                
        except KeyboardInterrupt:
            print(f"\nServer {self.server_id} stopped by user")
        
        # Final statistics
        elapsed = time.time() - start_time
        print("\n" + "=" * 60)
        print(f"Server {self.server_id} Statistics:")
        print(f"   Runtime: {elapsed:.1f} seconds")
        print(f"   Data points sent: {self.data_points_sent}")
        print(f"   Anomalies injected: {self.anomalies_injected}")
        if self.data_points_sent > 0:
            print(f"   Anomaly rate: {(self.anomalies_injected/self.data_points_sent)*100:.1f}%")


def main():
    parser = argparse.ArgumentParser(description='Simple Synthetic Server')
    parser.add_argument('--server-id', default='synthetic_server_1', help='Server ID')
    parser.add_argument('--duration', type=int, default=10, help='Duration in minutes')
    parser.add_argument('--interval', type=float, default=2.0, help='Interval between data points (seconds)')
    parser.add_argument('--api-url', default='http://127.0.0.1:8000', help='API URL')
    parser.add_argument('--anomaly-prob', type=float, default=0.15, help='Anomaly probability')
    
    args = parser.parse_args()
    
    print("Simple Synthetic Server for Anomaly Detection")
    print("=" * 60)
    
    # Check API server
    try:
        response = requests.get(f"{args.api_url}/health", timeout=5)
        if response.status_code == 200:
            print("API server is healthy")
        else:
            print("API server not responding")
            return
    except Exception as e:
        print(f"Cannot connect to API server: {e}")
        print("Please start the API server first: python start_server.py")
        return
    
    # Create and run server
    server = SimpleSyntheticServer(args.server_id, args.api_url)
    server.anomaly_probability = args.anomaly_prob
    server.run_server(args.duration, args.interval)


if __name__ == "__main__":
    main()

