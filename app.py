import datetime
import pickle
import random
import sqlite3
from pathlib import Path

import joblib
import numpy as np
from flask import Flask, jsonify, render_template, request
from sklearn.metrics import silhouette_score

from climate import climate_bp
from data_gen import generate_batch, random_batch_size

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "meteo.db"
MODEL_PATH = BASE_DIR / "model.pkl"

app = Flask(__name__)
app.register_blueprint(climate_bp, url_prefix="/api")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def add_new_batch(n=None):
    """Генерация и запись в таблицу history новых показаний метеостанции.
    Студент может вызвать её из /api/train, чтобы сымитировать работу станции.
    Возвращает список добавленных строк (Temperature, Humidity).
    """
    if n is None:
        n = random_batch_size()
    rows = generate_batch(n)
    conn = get_db()
    cur = conn.cursor()
    cur.executemany(
        "INSERT INTO history (Temperature, Humidity) VALUES (?, ?)", rows
    )
    conn.commit()
    conn.close()
    return rows


def load_artifact(path):
    """Загружает model.pkl (поддерживает и joblib, и стандартный pickle)."""
    try:
        return joblib.load(path)
    except Exception:
        with open(path, "rb") as f:
            return pickle.load(f)


def save_artifact(artifact, path):
    """Сохраняет обновлённую модель обратно в model.pkl."""
    try:
        joblib.dump(artifact, path)
    except Exception:
        with open(path, "wb") as f:
            pickle.dump(artifact, f)


def get_log_columns(conn):
    cur = conn.execute("PRAGMA table_info(training_logs)")
    return [row["name"] for row in cur.fetchall()]


def next_version(conn, cols):
    ver_col = next((c for c in cols if "ver" in c.lower()), None)
    if not ver_col:
        return 1
    row = conn.execute(
        f"SELECT {ver_col} FROM training_logs WHERE {ver_col} IS NOT NULL ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    if not row or row[0] is None:
        return 1
    raw = row[0]
    if isinstance(raw, (int, float)):
        return int(raw) + 1
    text = str(raw).strip()
    if text.isdigit():
        return int(text) + 1
    prefix = "".join(ch for ch in text if not ch.isdigit())
    digits = "".join(ch for ch in text if ch.isdigit())
    if digits:
        return f"{prefix}{int(digits) + 1}"
    return 1


def write_training_log(conn, version, status, inertia=None, silhouette=None):
    cols = get_log_columns(conn)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    values = {}
    for col in cols:
        low = col.lower()
        if low == "id":
            continue
        elif any(k in low for k in ("date", "time", "created", "updated", "timestamp")):
            values[col] = now_str
        elif "ver" in low:
            values[col] = version
        elif "status" in low or "state" in low:
            values[col] = status
        elif "inertia" in low:
            values[col] = round(float(inertia), 4) if inertia is not None else None
        elif "sil" in low:
            values[col] = round(float(silhouette), 4) if silhouette is not None else None

    col_names = list(values.keys())
    placeholders = ", ".join(["?"] * len(col_names))
    conn.execute(
        f"INSERT INTO training_logs ({', '.join(col_names)}) VALUES ({placeholders})",
        [values[c] for c in col_names],
    )
    conn.commit()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/training_logs", methods=["GET"])
@app.route("/api/logs", methods=["GET"])
def get_logs():
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT * FROM training_logs ORDER BY rowid DESC LIMIT 20"
        ).fetchall()
        return jsonify([dict(r) for r in rows])
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    finally:
        conn.close()


@app.route("/api/train", methods=["POST"])
def train_model():
    conn = get_db()
    cols = get_log_columns(conn)
    version = next_version(conn, cols)
    try:
        payload = request.get_json(silent=True) or {}
        if payload.get("simulate_error"):
            raise RuntimeError("Искусственная ошибка для проверки журнала")

        # 1. Генерируем новую порцию данных и пишем в SQLite
        batch = add_new_batch()

        # 2. Загружаем все данные из таблицы history
        rows = conn.execute(
            "SELECT Temperature, Humidity FROM history"
        ).fetchall()
        if len(rows) < 2:
            raise ValueError("Недостаточно данных в таблице history для дообучения")

        X_all = np.array([[r["Temperature"], r["Humidity"]] for r in rows], dtype=float)
        X_batch = np.array(batch, dtype=float)

        # 3. Загружаем существующую модель (без обучения с нуля) и дообучаем
        if not MODEL_PATH.exists():
            raise FileNotFoundError(f"Файл модели не найден: {MODEL_PATH.name}")

        artifact = load_artifact(MODEL_PATH)
        scaler = None
        if isinstance(artifact, dict):
            model = artifact.get("model")
            scaler = artifact.get("scaler")
            if model is None:
                raise ValueError("В словаре model.pkl отсутствует ключ 'model'")
        else:
            model = artifact

        if scaler is not None:
            if hasattr(scaler, "partial_fit"):
                scaler.partial_fit(X_batch)
            X_batch_fit = scaler.transform(X_batch)
            X_all_eval = scaler.transform(X_all)
        else:
            X_batch_fit = X_batch
            X_all_eval = X_all

        if not hasattr(model, "partial_fit"):
            raise TypeError("Загруженная модель не поддерживает дообучение (partial_fit)")

        model.partial_fit(X_batch_fit)
        save_artifact(artifact, MODEL_PATH)

        # 4. Считаем метрики качества и пишем успешный лог в training_logs
        inertia = float(model.inertia_)
        labels = model.predict(X_all_eval)
        unique_labels = len(set(labels))
        sil = float(silhouette_score(X_all_eval, labels)) if unique_labels > 1 else 0.0

        write_training_log(conn, version, "ok", inertia=inertia, silhouette=sil)
        return jsonify(
            {
                "status": "ok",
                "version": version,
                "added_rows": len(batch),
                "total_rows": len(rows),
                "inertia": round(inertia, 4),
                "silhouette": round(sil, 4),
            }
        )
    except Exception as exc:
        write_training_log(conn, version, f"error: {exc}", inertia=None, silhouette=None)
        return jsonify({"status": "error", "error": str(exc), "version": version}), 500
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=True)
