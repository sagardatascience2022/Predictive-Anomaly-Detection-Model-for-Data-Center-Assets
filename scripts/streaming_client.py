#!/usr/bin/env python3
"""
Streaming client for the Anomaly Detection API.

This client connects to the WebSocket stream and displays real-time
anomaly detection results in the terminal.
"""
import asyncio
import websockets
import json
import argparse
from datetime import datetime


class StreamingClient:
    def __init__(self, host='127.0.0.1', port=8000):
        self.host = host
        self.port = port
        self.uri = f"ws://{host}:{port}/stream"
        self.stats = {
            'total_points': 0,
            'anomalies': 0,
            'servers': set(),
            'start_time': None
        }
    
    async def connect_and_listen(self):
        """Connect to WebSocket and listen for messages."""
        try:
            async with websockets.connect(self.uri) as websocket:
                print(f"🔗 Connected to {self.uri}")
                print("📊 Listening for real-time anomaly detection...")
                print("=" * 80)
                
                self.stats['start_time'] = datetime.now()
                
                async for message in websocket:
                    await self.process_message(message)
                    
        except websockets.exceptions.ConnectionClosed:
            print("❌ Connection closed by server")
        except Exception as e:
            print(f"❌ Connection error: {e}")
    
    async def process_message(self, message):
        """Process incoming telemetry data."""
        try:
            data = json.loads(message)
            self.stats['total_points'] += 1
            self.stats['servers'].add(data['server_id'])
            
            # Check for anomalies
            is_anomaly = data.get('iso_anomaly', False) or (data.get('ae_score', 0) > 0.1)
            if is_anomaly:
                self.stats['anomalies'] += 1
                self.display_anomaly(data)
            else:
                self.display_normal(data)
            
            # Show stats every 10 points
            if self.stats['total_points'] % 10 == 0:
                self.display_stats()
                
        except json.JSONDecodeError as e:
            print(f"❌ JSON decode error: {e}")
        except Exception as e:
            print(f"❌ Processing error: {e}")
    
    def display_normal(self, data):
        """Display normal telemetry data."""
        timestamp = datetime.fromisoformat(data['timestamp'].replace('Z', '+00:00'))
        print(f"📈 {data['server_id']} | {timestamp.strftime('%H:%M:%S')} | "
              f"CPU: {data['cpu']:5.1f}% | Memory: {data['memory']:5.1f}% | "
              f"Disk: {data['disk']:5.1f}% | ISO: {data.get('iso_score', 0):.3f}")
    
    def display_anomaly(self, data):
        """Display anomaly alert."""
        timestamp = datetime.fromisoformat(data['timestamp'].replace('Z', '+00:00'))
        print(f"🚨 ANOMALY DETECTED!")
        print(f"   Server: {data['server_id']}")
        print(f"   Time: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"   Metrics: CPU={data['cpu']:.1f}% Memory={data['memory']:.1f}% Disk={data['disk']:.1f}%")
        print(f"   Scores: ISO={data.get('iso_score', 0):.3f} AE={data.get('ae_score', 0):.3f}")
        print(f"   Ground Truth: {'ANOMALY' if data.get('is_anomaly') else 'NORMAL'}")
        print("-" * 80)
    
    def display_stats(self):
        """Display current statistics."""
        elapsed = (datetime.now() - self.stats['start_time']).total_seconds()
        anomaly_rate = (self.stats['anomalies'] / self.stats['total_points']) * 100 if self.stats['total_points'] > 0 else 0
        
        print(f"\n📊 STATS | Points: {self.stats['total_points']} | "
              f"Anomalies: {self.stats['anomalies']} ({anomaly_rate:.1f}%) | "
              f"Servers: {len(self.stats['servers'])} | "
              f"Elapsed: {elapsed:.0f}s")
        print("=" * 80)


async def main():
    parser = argparse.ArgumentParser(description='Streaming client for anomaly detection API')
    parser.add_argument('--host', default='127.0.0.1', help='API host')
    parser.add_argument('--port', type=int, default=8000, help='API port')
    
    args = parser.parse_args()
    
    client = StreamingClient(args.host, args.port)
    
    print("🔍 Anomaly Detection Streaming Client")
    print(f"Connecting to: {client.uri}")
    print("Press Ctrl+C to stop")
    print()
    
    try:
        await client.connect_and_listen()
    except KeyboardInterrupt:
        print("\n👋 Client stopped by user")
    except Exception as e:
        print(f"❌ Client error: {e}")


if __name__ == "__main__":
    asyncio.run(main())

