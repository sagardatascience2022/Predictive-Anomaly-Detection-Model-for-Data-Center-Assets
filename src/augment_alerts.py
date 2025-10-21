"""Augment alerts with context: feature snapshots and preceding trends.

Reads a scored CSV and alerts CSV (produced by train_and_evaluate.py) and adds columns:
- snapshot_cpu/memory/disk: values at alert start
- prev_mean_*/prev_std_*/prev_slope_*_per_min: stats/slope over preceding window
- num_points_prev_window, num_anomalies_prev_window

Writes output CSV with additional columns.
"""
from pathlib import Path
import argparse
import pandas as pd
import numpy as np


def compute_slope(times, values):
    # times: pandas.DatetimeIndex or array-like; values: numeric
    if len(values) < 2:
        return np.nan
    # convert to minutes since epoch
    t = np.array([(pd.to_datetime(x) - pd.Timestamp('1970-01-01')).total_seconds() / 60.0 for x in times])
    try:
        coef = np.polyfit(t, values, 1)
        # coefficient is slope per minute
        return float(coef[0])
    except Exception:
        return np.nan


def augment(scored_csv, alerts_csv, out_csv, pre_window_minutes=60, last_n=4, windows_minutes=(15,60,240)):
    scored = pd.read_csv(scored_csv, parse_dates=['timestamp'])
    alerts = pd.read_csv(alerts_csv, parse_dates=['start', 'end'])

    scored = scored.sort_values(['server_id', 'timestamp'])

    rows = []
    pctiles = [10,25,50,75,90]
    for _, alert in alerts.iterrows():
        sid = alert['server_id']
        start = pd.to_datetime(alert['start'])
        model = alert.get('model', '')

        server_df = scored[scored['server_id'] == sid].sort_values('timestamp')
        # snapshot at start (closest timestamp <= start)
        before_or_at = server_df[server_df['timestamp'] <= start]
        if before_or_at.empty:
            snapshot = {'cpu': np.nan, 'memory': np.nan, 'disk': np.nan}
        else:
            snapshot_row = before_or_at.iloc[-1]
            snapshot = {'cpu': float(snapshot_row['cpu']), 'memory': float(snapshot_row['memory']), 'disk': float(snapshot_row['disk'])}

        out_row = {**alert.to_dict(), 'snapshot_cpu': snapshot['cpu'], 'snapshot_memory': snapshot['memory'], 'snapshot_disk': snapshot['disk']}

        # last N raw values (most recent first)
        last_vals = before_or_at.tail(last_n)
        for metric in ['cpu','memory','disk']:
            vals = list(last_vals[metric].astype(float).values[::-1]) if not last_vals.empty else []
            for i in range(last_n):
                out_row[f'last_{metric}_{i}'] = float(vals[i]) if i < len(vals) else np.nan

        # compute stats for multiple windows
        for w in windows_minutes:
            window_start = start - pd.Timedelta(minutes=w)
            window_df = server_df[(server_df['timestamp'] > window_start) & (server_df['timestamp'] <= start)]
            num_points = len(window_df)
            num_anoms = int(window_df['is_anomaly'].sum()) if 'is_anomaly' in window_df.columns else 0
            out_row[f'num_points_prev_{w}m'] = num_points
            out_row[f'num_anoms_prev_{w}m'] = num_anoms
            for metric in ['cpu','memory','disk']:
                vals = window_df[metric].astype(float).values if num_points>0 else np.array([])
                out_row[f'prev_mean_{metric}_{w}m'] = float(np.nanmean(vals)) if len(vals)>0 else np.nan
                out_row[f'prev_std_{metric}_{w}m'] = float(np.nanstd(vals)) if len(vals)>0 else np.nan
                # percentiles
                for p in pctiles:
                    key = f'prev_pct_{p}_{metric}_{w}m'
                    out_row[key] = float(np.nanpercentile(vals, p)) if len(vals)>0 else np.nan
                # slope over window
                out_row[f'prev_slope_{metric}_{w}m_per_min'] = compute_slope(window_df['timestamp'].values, vals) if len(vals)>0 else np.nan

        # model-specific stats inside the alert window (start..end)
        alert_end = pd.to_datetime(alert['end'])
        in_window = server_df[(server_df['timestamp'] >= start) & (server_df['timestamp'] <= alert_end)]
        for score_col_prefix in ['iso_score', 'ae_score']:
            vals = in_window.get(score_col_prefix, pd.Series(dtype=float)).astype(float).values if not in_window.empty else np.array([])
            out_row[f'win_{score_col_prefix}_count'] = int(len(vals))
            out_row[f'win_{score_col_prefix}_mean'] = float(np.nanmean(vals)) if len(vals)>0 else np.nan
            out_row[f'win_{score_col_prefix}_std'] = float(np.nanstd(vals)) if len(vals)>0 else np.nan
            out_row[f'win_{score_col_prefix}_min'] = float(np.nanmin(vals)) if len(vals)>0 else np.nan
            out_row[f'win_{score_col_prefix}_max'] = float(np.nanmax(vals)) if len(vals)>0 else np.nan
            for p in pctiles:
                out_row[f'win_{score_col_prefix}_pct_{p}'] = float(np.nanpercentile(vals, p)) if len(vals)>0 else np.nan

        rows.append(out_row)

    out_df = pd.DataFrame.from_records(rows)
    Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_csv, index=False)
    print(f'Wrote augmented alerts to {out_csv} ({len(out_df)} alerts)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--scored', default='results/scored.csv')
    parser.add_argument('--alerts', default='results/alerts.csv')
    parser.add_argument('--out', default='results/alerts_with_context.csv')
    parser.add_argument('--pre-window', type=int, default=60, help='preceding window in minutes')
    args = parser.parse_args()
    augment(args.scored, args.alerts, args.out, pre_window_minutes=args.pre_window)
