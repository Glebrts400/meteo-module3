import random
import sqlite3
from pathlib import Path

from flask import Flask, jsonify, render_template, request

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
    """Экспертная утилита: сгенерировать и записать в history новую порцию.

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


@app.route("/")
def index():
    return render_template("index.html")

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)