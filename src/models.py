"""Model builders: IsolationForest and Keras Autoencoder for anomaly detection."""
from pathlib import Path
import joblib
import numpy as np

from sklearn.ensemble import IsolationForest



def build_isolation_forest(contamination=0.01, random_state=0):
    clf = IsolationForest(contamination=contamination, random_state=random_state, n_jobs=-1)
    return clf


def build_autoencoder(input_dim, encoding_dim=16):
    # Lazy import tensorflow/keras to avoid hard dependency when not training AE
    try:
        import tensorflow as tf
        from tensorflow import keras
    except Exception as e:
        raise ImportError('TensorFlow is required to build the autoencoder.') from e

    inputs = keras.Input(shape=(input_dim,))
    x = keras.layers.Dense(max(64, encoding_dim*4), activation='relu')(inputs)
    x = keras.layers.Dense(encoding_dim*2, activation='relu')(x)
    encoded = keras.layers.Dense(encoding_dim, activation='relu')(x)
    x = keras.layers.Dense(encoding_dim*2, activation='relu')(encoded)
    x = keras.layers.Dense(max(64, encoding_dim*4), activation='relu')(x)
    outputs = keras.layers.Dense(input_dim, activation='linear')(x)
    model = keras.Model(inputs, outputs)
    model.compile(optimizer='adam', loss='mse')
    return model


def save_model(obj, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    # If obj is a Keras model, save via model.save, otherwise use joblib
    try:
        import tensorflow as tf
        from tensorflow import keras
        is_keras = isinstance(obj, keras.Model)
    except Exception:
        is_keras = False

    if is_keras:
        obj.save(str(p))
    else:
        joblib.dump(obj, p)


def load_model(path):
    p = Path(path)
    try:
        # If tensorflow is available, prefer keras.load_model for TF models
        import tensorflow as tf
        from tensorflow import keras
        if (p / 'saved_model.pb').exists() or p.suffix in ['.h5', '.keras']:
            return keras.models.load_model(str(p))
    except Exception:
        pass
    return joblib.load(p)
