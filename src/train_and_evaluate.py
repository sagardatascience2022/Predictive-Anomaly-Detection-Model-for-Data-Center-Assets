"""Train IsolationForest and Autoencoder, score data, set thresholds, and produce reports/plots."""
from pathlib import Path
import argparse
import joblib
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.model_selection import train_test_split
from sklearn.metrics import precision_recall_fscore_support

from models import build_isolation_forest, build_autoencoder, save_model


def train_isolation_forest(X_train, contamination=0.01):
    clf = build_isolation_forest(contamination=contamination)
    clf.fit(X_train)
    return clf


def score_isolation_forest(clf, X):
    # anomaly score: -clf.score_samples (higher -> more anomalous)
    scores = -clf.score_samples(X)
    return scores


def train_autoencoder(X_train, input_dim, epochs=10, batch_size=256):
    model = build_autoencoder(input_dim)
    model.fit(X_train, X_train, epochs=epochs, batch_size=batch_size, validation_split=0.1, verbose=1)
    return model


def score_autoencoder(model, X):
    recon = model.predict(X)
    mse = np.mean(np.square(X - recon), axis=1)
    return mse


def pick_threshold(scores, percentile=99):
    return np.percentile(scores, percentile)


def find_best_threshold(scores, true_mask_positions):
    """Find threshold on `scores` that maximizes F1 against true labels at positions provided."""
    # true_mask_positions: boolean array or positions where true labels are 1
    # We'll scan possible thresholds between min and max score
    y_true = np.zeros(len(scores), dtype=int)
    # if positions are indexes list, set ones
    if isinstance(true_mask_positions, (list, tuple, np.ndarray)) and len(true_mask_positions) > 0 and np.max(true_mask_positions) < len(scores):
        y_true[true_mask_positions] = 1
    else:
        # assume boolean mask
        y_true = np.asarray(true_mask_positions).astype(int)

    low, high = np.nanmin(scores), np.nanmax(scores)
    thresholds = np.linspace(low, high, 200)
    best = {'th': thresholds[0], 'f1': -1, 'prec': 0, 'rec': 0}
    from sklearn.metrics import f1_score, precision_score, recall_score
    for t in thresholds:
        y_pred = (scores > t).astype(int)
        f = f1_score(y_true, y_pred, zero_division=0)
        if f > best['f1']:
            best['f1'] = f
            best['th'] = t
            best['prec'] = precision_score(y_true, y_pred, zero_division=0)
            best['rec'] = recall_score(y_true, y_pred, zero_division=0)
    return best


def aggregate_alerts(df, model_flag_col, score_col, max_gap_minutes=60):
    """Aggregate consecutive anomaly points into events per server.

    Returns DataFrame with columns: server_id, model, start, end, duration_minutes, max_score, any_label, anomaly_types
    """
    records = []
    gap = pd.Timedelta(minutes=max_gap_minutes)
    for sid, g in df.groupby('server_id'):
        g = g.sort_values('timestamp')
        anom = g[g[model_flag_col]]
        if anom.empty:
            continue
        times = pd.to_datetime(anom['timestamp']).reset_index(drop=True)
        scores = anom[score_col].values
        types = anom.get('anomaly_type', pd.Series(['']*len(anom))).values
        # group by gaps
        start_idx = 0
        for i in range(1, len(times)):
            if times[i] - times[i-1] > gap:
                # close group start_idx..i-1
                grp = anom.iloc[start_idx:i]
                records.append({
                    'server_id': sid,
                    'model': model_flag_col,
                    'start': grp['timestamp'].iloc[0],
                    'end': grp['timestamp'].iloc[-1],
                    'duration_minutes': (pd.to_datetime(grp['timestamp'].iloc[-1]) - pd.to_datetime(grp['timestamp'].iloc[0])).total_seconds()/60.0,
                    'max_score': float(grp[score_col].max()),
                    'any_label': int(grp['is_anomaly'].any()),
                    'anomaly_types': ';'.join(sorted(set([t for t in grp.get('anomaly_type', ['']).astype(str) if t]))),
                })
                start_idx = i
        # final group
        grp = anom.iloc[start_idx:len(times)]
        records.append({
            'server_id': sid,
            'model': model_flag_col,
            'start': grp['timestamp'].iloc[0],
            'end': grp['timestamp'].iloc[-1],
            'duration_minutes': (pd.to_datetime(grp['timestamp'].iloc[-1]) - pd.to_datetime(grp['timestamp'].iloc[0])).total_seconds()/60.0,
            'max_score': float(grp[score_col].max()),
            'any_label': int(grp['is_anomaly'].any()),
            'anomaly_types': ';'.join(sorted(set([t for t in grp.get('anomaly_type', ['']).astype(str) if t]))),
        })
    return pd.DataFrame.from_records(records)


def plot_metric_time(df, ts_col, value_col, anomalies_ts, out_png):
    """df is expected to be a DataFrame (can be reset_index). anomalies_ts is an iterable of timestamps to highlight."""
    plt.figure(figsize=(14,4))
    sns.lineplot(x=ts_col, y=value_col, data=df, label=value_col)
    if anomalies_ts is not None and len(anomalies_ts) > 0:
        mask = df[ts_col].isin(anomalies_ts)
        if mask.any():
            sns.scatterplot(x=df.loc[mask, ts_col], y=df.loc[mask, value_col], color='red', label='anomaly')
    plt.tight_layout()
    plt.savefig(out_png)
    plt.close()


def main(processed_pkl, out_dir, contamination=0.01):
    data = joblib.load(processed_pkl)
    df = data['df']
    features = data['features']

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # split on time per server: train on first 60% time for each server (assumed mostly normal)
    # Build positional train/test indices (per-group time split)
    X = df[features].values
    positions = np.arange(len(df))
    train_pos = []
    test_pos = []
    for sid, g in df.groupby('server_id'):
        pos = np.where(df['server_id'].values == sid)[0]
        n = len(pos)
        cut = int(n * 0.6)
        train_pos.extend(pos[:cut].tolist())
        test_pos.extend(pos[cut:].tolist())

    X_train = X[train_pos]
    X_test = X[test_pos]

    # Isolation Forest
    iso = train_isolation_forest(X_train, contamination=contamination)
    iso_scores = score_isolation_forest(iso, X)
    df['iso_score'] = iso_scores
    # find best threshold on labeled test positions to improve recall/precision tradeoff
    best_iso = find_best_threshold(df['iso_score'].values, test_pos)
    iso_thresh = best_iso['th']
    df['iso_anomaly'] = df['iso_score'] > iso_thresh

    save_model(iso, out / 'isolation_forest.joblib')

    # Autoencoder (optional - requires tensorflow). If TF not available, skip gracefully.
    try:
        ae = train_autoencoder(X_train, input_dim=X.shape[1], epochs=10)
        ae_scores = score_autoencoder(ae, X)
        df['ae_score'] = ae_scores
        best_ae = find_best_threshold(df['ae_score'].values, test_pos)
        ae_thresh = best_ae['th']
        df['ae_anomaly'] = df['ae_score'] > ae_thresh
        # save using a .keras extension for native Keras format
        save_model(ae, out / 'autoencoder.keras')
    except Exception as e:
        print('Skipping autoencoder because of error:', e)
        df['ae_score'] = np.nan
        df['ae_anomaly'] = False

    # Combine and write report
    df_out = df[['timestamp', 'server_id', 'cpu', 'memory', 'disk', 'is_anomaly', 'anomaly_type', 'iso_score', 'iso_anomaly', 'ae_score', 'ae_anomaly']]
    df_out.to_csv(out / 'scored.csv', index=False)

    # aggregate alerts per model and save
    alerts_iso = aggregate_alerts(df, 'iso_anomaly', 'iso_score')
    alerts_ae = aggregate_alerts(df, 'ae_anomaly', 'ae_score')
    alerts = pd.concat([alerts_iso, alerts_ae], ignore_index=True)
    alerts.to_csv(out / 'alerts.csv', index=False)

    # simple metrics against synthetic label
    for name in ['iso_anomaly', 'ae_anomaly']:
        y_true = df['is_anomaly'].astype(int).values
        y_pred = df[name].astype(int).values
        p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average='binary', zero_division=0)
        print(f'{name}: precision={p:.3f} recall={r:.3f} f1={f:.3f}')

    # plots per server for cpu
    for sid, g in df.groupby('server_id'):
        out_png = out / f'{sid}_cpu.png'
        anomalies_ts = g.loc[g['iso_anomaly'] | g['ae_anomaly'], 'timestamp'].tolist()
        plot_metric_time(g.reset_index(), 'timestamp', 'cpu', anomalies_ts, out_png)

    print(f'Results saved to {out}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', default='data/processed/processed.pkl')
    parser.add_argument('--out', default='results')
    parser.add_argument('--contamination', type=float, default=0.01)
    args = parser.parse_args()
    main(args.data, args.out, contamination=args.contamination)
