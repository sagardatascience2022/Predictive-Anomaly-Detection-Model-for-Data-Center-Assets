# Predictive Anomaly Detection Model for Data Center Assets

This project simulates telemetry from multiple servers and demonstrates anomaly detection using Isolation Forest and a Keras Autoencoder.

Structure:

- `src/generate_synthetic.py` - generate synthetic telemetry and anomalies
- `src/preprocess.py` - feature engineering, lag/rolling features, scaling
- `src/models.py` - model builders and save/load helpers
- `src/train_and_evaluate.py` - training, scoring, thresholding, and plots
- `requirements.txt` - Python dependencies

Quick start (Windows PowerShell):

```powershell
python -m pip install -r requirements.txt
python src/generate_synthetic.py --out data/raw/synthetic.csv
python src/preprocess.py --in data/raw/synthetic.csv --out data/processed/processed.pkl
python src/train_and_evaluate.py --data data/processed/processed.pkl --out results
```
