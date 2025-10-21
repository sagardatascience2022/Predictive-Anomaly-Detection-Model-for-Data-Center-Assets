"""Generate synthetic telemetry for multiple servers with injected anomalies.

Produces a CSV with columns: timestamp, server_id, cpu, memory, disk, is_anomaly, anomaly_type
"""
from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from datetime import timedelta


def generate_baseline(series_index, seed=0, daily_amp=10, weekly_amp=5, base=30):
    rng = np.random.RandomState(seed)
    t = np.arange(len(series_index))
    # daily seasonality (24h -> 96 intervals per day at 15-min)
    daily = daily_amp * np.sin(2 * np.pi * (t % 96) / 96 - 0.5)
    # weekly seasonality (7 days)
    weekly = weekly_amp * np.sin(2 * np.pi * (t % (96*7)) / (96*7))
    noise = rng.normal(scale=2.0, size=len(t))
    return base + daily + weekly + noise


def inject_anomalies(df, seed=1):
    rng = np.random.RandomState(seed)
    df = df.copy()
    df['is_anomaly'] = 0
    df['anomaly_type'] = ''

    servers = df['server_id'].unique()
    for srv in servers:
        srv_idx = df['server_id'] == srv
        times = df[srv_idx].index
        n = len(times)

        # Gradual degradation in memory: pick random start for a leak lasting several days
        if rng.rand() < 0.6:
            start = rng.randint(0, n - 96*3)
            length = rng.randint(96*2, 96*7)  # 2-7 days
            slope = rng.uniform(0.01, 0.05)
            idx = times[start:start+length]
            df.loc[idx, 'memory'] += slope * np.arange(len(idx))
            # mark a sudden spike at end
            end_idx = times[start+length-1]
            df.loc[end_idx, 'memory'] += rng.uniform(20, 40)
            df.loc[idx, 'is_anomaly'] = 1
            df.loc[idx, 'anomaly_type'] = 'memory_leak'

        # Sudden spikes/drops in disk or cpu
        for _ in range(rng.randint(2,5)):
            pos = rng.randint(0, n)
            dur = rng.randint(1, 6)  # 15min to 1.5hr
            idx = times[pos:pos+dur]
            if rng.rand() < 0.5:
                df.loc[idx, 'disk'] += rng.uniform(50, 200)
                typ = 'disk_spike'
            else:
                df.loc[idx, 'cpu'] -= rng.uniform(30, 60)
                typ = 'cpu_drop'
            df.loc[idx, 'is_anomaly'] = 1
            # if already set to some anomaly, append
            prev = df.loc[idx, 'anomaly_type']
            df.loc[idx, 'anomaly_type'] = prev.str.cat(pd.Series([typ]*len(idx), index=idx), sep=';').str.strip(';')

        # Persistent deviation: shift baseline for cpu
        if rng.rand() < 0.4:
            start = rng.randint(0, n - 96*2)
            idx = times[start:]
            shift = rng.uniform(10, 25)
            df.loc[idx, 'cpu'] += shift
            df.loc[idx, 'is_anomaly'] = 1
            prev = df.loc[idx, 'anomaly_type']
            df.loc[idx, 'anomaly_type'] = prev.str.cat(pd.Series(['cpu_shift']*len(idx), index=idx), sep=';').str.strip(';')

        # Correlated anomalies: high cpu leads to temporary disk increase
        for _ in range(rng.randint(1,3)):
            pos = rng.randint(0, n-10)
            idx = times[pos:pos+10]
            df.loc[idx, 'cpu'] += rng.uniform(20, 40)
            df.loc[idx, 'disk'] += rng.uniform(10, 80)
            df.loc[idx, 'is_anomaly'] = 1
            prev = df.loc[idx, 'anomaly_type']
            df.loc[idx, 'anomaly_type'] = prev.str.cat(pd.Series(['correlated_cpu_disk']*len(idx), index=idx), sep=';').str.strip(';')

    return df


def main(out_path, months=6, servers=7, seed=0):
    rng = np.random.RandomState(seed)
    start = pd.Timestamp('2024-01-01')
    freq = '15T'
    periods = int(30.4375 * months * 24 * 4 / 30.4375)  # approx months to periods; simpler: months*30*24*4
    periods = months * 30 * 24 * 4
    idx = pd.date_range(start, periods=periods, freq=freq)

    rows = []
    for s in range(servers):
        cpu_base = generate_baseline(idx, seed=seed + s, daily_amp=15 + rng.uniform(-3,3), weekly_amp=7 + rng.uniform(-2,2), base=30 + rng.uniform(-5,5))
        mem_base = generate_baseline(idx, seed=seed + s + 100, daily_amp=5, weekly_amp=2, base=40 + rng.uniform(-5,5))
        disk_base = generate_baseline(idx, seed=seed + s + 200, daily_amp=3, weekly_amp=1, base=5 + rng.uniform(-2,2))
        # make disk bursty
        disk_noise = np.abs(rng.normal(scale=1.0, size=len(idx)))
        disk = disk_base + disk_noise * rng.choice([0,1,2,5], size=len(idx), p=[0.6,0.2,0.15,0.05])

        df = pd.DataFrame({
            'timestamp': idx,
            'server_id': f'server_{s+1}',
            'cpu': np.clip(cpu_base + rng.normal(scale=3.0, size=len(idx)), 0, 100),
            'memory': np.clip(mem_base + rng.normal(scale=2.0, size=len(idx)), 0, 100),
            'disk': np.clip(disk, 0, None),
        }).set_index('timestamp')

        df = inject_anomalies(df, seed=seed + s)
        rows.append(df.reset_index())

    full = pd.concat(rows, ignore_index=True)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    full.to_csv(out, index=False)
    print(f'Wrote synthetic data to {out} with {len(full)} rows')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default='data/raw/synthetic.csv')
    parser.add_argument('--months', type=int, default=6)
    parser.add_argument('--servers', type=int, default=7)
    parser.add_argument('--seed', type=int, default=0)
    args = parser.parse_args()
    main(args.out, months=args.months, servers=args.servers, seed=args.seed)
