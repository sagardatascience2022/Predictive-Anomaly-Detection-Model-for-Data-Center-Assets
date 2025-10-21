"""Preprocess synthetic telemetry: time features, lags, rolling stats, scaling.

Saves a pickled dict with processed DataFrame, scaler, and feature list.
"""
from pathlib import Path
import argparse
import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
import joblib


def add_time_features(df):
    df = df.copy()
    df['hour'] = df['timestamp'].dt.hour
    df['dayofweek'] = df['timestamp'].dt.dayofweek
    df['day'] = df['timestamp'].dt.day
    return df


def add_lags(group, cols, lags=[1,2,3,4,8,16]):
    g = group.copy()
    for c in cols:
        for l in lags:
            g[f'{c}_lag_{l}'] = g[c].shift(l)
    return g


def add_rolling(group, cols, windows=[4,16,96]):
    g = group.copy()
    for c in cols:
        for w in windows:
            g[f'{c}_roll_mean_{w}'] = g[c].rolling(window=w, min_periods=1).mean()
            g[f'{c}_roll_std_{w}'] = g[c].rolling(window=w, min_periods=1).std().fillna(0)
    return g


def preprocess(in_csv, out_pkl, scaler_out=None):
    df = pd.read_csv(in_csv, parse_dates=['timestamp'])
    df = add_time_features(df)

    cols = ['cpu', 'memory', 'disk']
    df = df.sort_values(['server_id', 'timestamp'])

    groups = []
    for sid, g in df.groupby('server_id'):
        g2 = add_lags(g, cols)
        g2 = add_rolling(g2, cols)
        groups.append(g2)
    proc = pd.concat(groups, ignore_index=True)

    # drop rows with NaN from lags
    proc = proc.dropna()

    feature_cols = [c for c in proc.columns if c not in ['timestamp', 'server_id', 'is_anomaly', 'anomaly_type']]

    scaler = StandardScaler()
    proc[feature_cols] = scaler.fit_transform(proc[feature_cols])

    out = Path(out_pkl)
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({'df': proc, 'scaler': scaler, 'features': feature_cols}, out)
    if scaler_out:
        joblib.dump(scaler, scaler_out)
    print(f'Wrote processed data to {out} with {len(proc)} rows')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--in', dest='in_csv', default='data/raw/synthetic.csv')
    parser.add_argument('--out', dest='out_pkl', default='data/processed/processed.pkl')
    parser.add_argument('--scaler-out', dest='scaler_out', default=None)
    args = parser.parse_args()
    preprocess(args.in_csv, args.out_pkl, args.scaler_out)
