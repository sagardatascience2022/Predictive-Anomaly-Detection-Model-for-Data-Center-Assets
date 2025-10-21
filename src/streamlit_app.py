"""Simple Streamlit app to inspect telemetry and run online scoring using saved models.

Features:
- Load raw telemetry from data/raw/synthetic.csv (if present)
- Load preprocessing metadata from data/processed/processed.pkl (scaler + features list)
- Load IsolationForest and Autoencoder (when available)
- Select a server and recent window, view metrics and request scores for selected rows
"""
from pathlib import Path
import pandas as pd
import numpy as np
import joblib
import streamlit as st
from datetime import datetime
import traceback

BASE = Path(__file__).resolve().parents[1]
RAW_CSV = BASE / 'data' / 'raw' / 'synthetic.csv'
PROCESSED = BASE / 'data' / 'processed' / 'processed.pkl'
ISO_MODEL = BASE / 'results' / 'isolation_forest.joblib'
AE_MODEL = BASE / 'results' / 'autoencoder.keras'
SCORED_CSV = BASE / 'results' / 'scored.csv'


@st.cache_data
def load_raw():
    if RAW_CSV.exists():
        return pd.read_csv(RAW_CSV, parse_dates=['timestamp'])
    return pd.DataFrame()


@st.cache_resource
def load_resources():
    res = {}
    if PROCESSED.exists():
        try:
            data = joblib.load(PROCESSED)
            res['scaler'] = data.get('scaler')
            res['features'] = data.get('features')
        except Exception:
            res['scaler'] = None
            res['features'] = None
    else:
        res['scaler'] = None
        res['features'] = None

    if ISO_MODEL.exists():
        try:
            res['iso'] = joblib.load(ISO_MODEL)
        except Exception:
            res['iso'] = None
    else:
        res['iso'] = None

    if AE_MODEL.exists():
        try:
            from tensorflow import keras
            res['ae'] = keras.models.load_model(str(AE_MODEL))
        except Exception:
            res['ae'] = None
    else:
        res['ae'] = None

    # iso threshold heuristic
    res['iso_threshold'] = None
    if SCORED_CSV.exists():
        try:
            df = pd.read_csv(SCORED_CSV)
            if 'iso_score' in df.columns:
                res['iso_threshold'] = float(np.percentile(df['iso_score'].dropna().values, 99))
        except Exception:
            res['iso_threshold'] = None

    return res


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df['hour'] = df['timestamp'].dt.hour
    df['dayofweek'] = df['timestamp'].dt.dayofweek
    df['day'] = df['timestamp'].dt.day
    return df


def build_features_for_row(row: pd.Series, history: pd.DataFrame = None, features_list=None):
    df = pd.DataFrame([row])
    df = add_time_features(df)
    # simple lag_1 placeholders
    for metric in ['cpu', 'memory', 'disk']:
        if history is not None and len(history) > 0:
            df[f'{metric}_lag_1'] = float(history.iloc[-1][metric])
        else:
            df[f'{metric}_lag_1'] = 0.0

    for metric in ['cpu', 'memory', 'disk']:
        # small-window roll mean/std using history if available
        if history is not None and len(history) >= 4:
            window = history[metric].iloc[-4:]
            df[f'{metric}_roll_mean_4'] = float(window.mean())
            df[f'{metric}_roll_std_4'] = float(window.std())
        else:
            df[f'{metric}_roll_mean_4'] = float(df[metric])
            df[f'{metric}_roll_std_4'] = 0.0

    if features_list is not None:
        feat_df = pd.DataFrame(columns=features_list)
        for c in features_list:
            if c in df.columns:
                feat_df[c] = df[c]
            else:
                feat_df[c] = 0.0
        return feat_df
    return df


def main():
    st.title('Telemetry Anomaly Scoring — Streamlit Demo')

    st.sidebar.title('Settings')
    resources = load_resources()
    df_raw = load_raw()

    st.sidebar.markdown('Resources')
    st.sidebar.write({
        'processed_exists': PROCESSED.exists(),
        'iso_model': ISO_MODEL.exists(),
        'ae_model': AE_MODEL.exists()
    })

    if df_raw.empty:
        st.warning('Raw telemetry not found at data/raw/synthetic.csv — some features will be unavailable.')
    else:
        servers = sorted(df_raw['server_id'].unique())
        server = st.sidebar.selectbox('Select server', servers)
        window = st.sidebar.slider('Last N rows to display', 1, 200, 24)

        df_srv = df_raw[df_raw['server_id'] == server].sort_values('timestamp')
        st.subheader(f'Latest {window} rows for {server}')
        st.dataframe(df_srv.tail(window).reset_index(drop=True))

        # allow scoring last row
        if st.button('Score latest row'):
            last = df_srv.tail(1).iloc[0]
            hist = df_srv.tail(min(len(df_srv), 100))
            try:
                feat_df = build_features_for_row(last, history=hist, features_list=resources.get('features'))
                if resources.get('scaler') is None or resources.get('features') is None:
                    st.error('Processed scaler or feature list not available; cannot scale features.')
                else:
                    X = resources['scaler'].transform(feat_df[resources['features']])
                    out = {'cpu': float(last['cpu']), 'timestamp': str(last['timestamp']), 'server_id': server}
                    if resources.get('iso') is not None:
                        iso_score = -resources['iso'].score_samples(X)[0]
                        out['iso_score'] = float(iso_score)
                        out['iso_anomaly'] = bool(resources.get('iso_threshold') is not None and iso_score > resources['iso_threshold'])
                    else:
                        out['iso_score'] = None
                        out['iso_anomaly'] = None
                    if resources.get('ae') is not None:
                        try:
                            recon = resources['ae'].predict(X)
                            ae_mse = float(np.mean(np.square(X - recon), axis=1)[0])
                            out['ae_score'] = ae_mse
                        except Exception:
                            out['ae_score'] = None
                    else:
                        out['ae_score'] = None
                    st.json(out)
            except Exception as e:
                st.error('Failed to compute features or score: ' + str(e))
                st.text(traceback.format_exc())

    st.markdown('---')
    st.subheader('Manual single-row scoring')
    with st.form('manual'):
        ts = st.text_input('timestamp (ISO)', datetime.now().isoformat())
        sid = st.text_input('server_id', 'server_1')
        cpu = st.number_input('cpu', value=10.0)
        memory = st.number_input('memory', value=30.0)
        disk = st.number_input('disk', value=5.0)
        submitted = st.form_submit_button('Score')
        if submitted:
            row = {'timestamp': ts, 'server_id': sid, 'cpu': cpu, 'memory': memory, 'disk': disk}
            hist = None
            if not df_raw.empty:
                dfh = df_raw[df_raw['server_id'] == sid].sort_values('timestamp')
                if len(dfh) > 0:
                    hist = dfh
            try:
                feat_df = build_features_for_row(pd.Series(row), history=hist, features_list=resources.get('features'))
                if resources.get('scaler') is None or resources.get('features') is None:
                    st.error('Processed scaler or feature list not available; cannot scale features.')
                else:
                    X = resources['scaler'].transform(feat_df[resources['features']])
                    out = {'cpu': float(cpu), 'timestamp': str(ts), 'server_id': sid}
                    if resources.get('iso') is not None:
                        iso_score = -resources['iso'].score_samples(X)[0]
                        out['iso_score'] = float(iso_score)
                        out['iso_anomaly'] = bool(resources.get('iso_threshold') is not None and iso_score > resources['iso_threshold'])
                    else:
                        out['iso_score'] = None
                        out['iso_anomaly'] = None
                    if resources.get('ae') is not None:
                        try:
                            recon = resources['ae'].predict(X)
                            ae_mse = float(np.mean(np.square(X - recon), axis=1)[0])
                            out['ae_score'] = ae_mse
                        except Exception:
                            out['ae_score'] = None
                    else:
                        out['ae_score'] = None
                    st.json(out)
            except Exception as e:
                st.error('Failed to compute features or score: ' + str(e))
                st.text(traceback.format_exc())


if __name__ == '__main__':
    main()
