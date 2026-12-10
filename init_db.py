import sqlite3
import pickle
import numpy as np
from sklearn.cluster import MiniBatchKMeans

from data_gen import generate_batch

DB_PATH = "meteo.db"
MODEL_PATH = "model.pkl"
N_INITIAL = 200          # стартовая история (по инструкции 200–500)
RANDOM_STATE = 42

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS history")
    cur.execute("DROP TABLE IF EXISTS training_logs")

    cur.execute("""
        CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            Temperature REAL NOT NULL,
            Humidity REAL NOT NULL,
            timestamp TEXT DEFAULT (datetime('now'))
        )
    """)

    cur.execute("""
        CREATE TABLE training_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            model_version TEXT NOT NULL,
            status TEXT NOT NULL,
            inertia REAL,
            silhouette REAL
        )
    """)

    rows = generate_batch(N_INITIAL, seed=RANDOM_STATE)
    cur.executemany(
        "INSERT INTO history (Temperature, Humidity) VALUES (?, ?)", rows
    )
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM history")
    count = cur.fetchone()[0]
    conn.close()
    print(f"[init_db] history: {count} строк, training_logs создана.")
    return rows

def train_initial_model(rows):
    X = np.array(rows, dtype=float)
    model = MiniBatchKMeans(
        n_clusters=5,
        random_state=RANDOM_STATE,
        batch_size=64,
        n_init=10,
    )
    model.fit(X)

    payload = {"model": model, "version": 1}
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(payload, f)

    print(f"[init_db] model.pkl сохранена: version=1, "
          f"inertia={model.inertia_:.2f}, clusters={model.n_clusters}")

if __name__ == "__main__":
    rows = init_db()
    train_initial_model(rows)
    print("[init_db] Готово.") 
