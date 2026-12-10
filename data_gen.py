"""Генератор реалистичных показаний метеостанции.
"""

import random
import numpy as np

# 5 смысловых зон (границы), центр в каждой — случайный
ZONES = [
    ((28.0, 36.0), (28.0, 45.0)),   # hot_dry
    ((28.0, 36.0), (60.0, 78.0)),   # hot_humid
    ((14.0, 22.0), (28.0, 45.0)),   # cold_dry
    ((14.0, 22.0), (60.0, 78.0)),   # cold_humid
    ((22.0, 28.0), (45.0, 60.0)),   # comfort
]

N_CLUSTERS = 5
MIN_BATCH = 20
MAX_BATCH = 100

T_RANGE = (14.0, 36.0)
H_RANGE = (28.0, 78.0)

def random_batch_size():
    """Случайный размер порции для дообучения: 20–100 строк."""
    return random.randint(MIN_BATCH, MAX_BATCH)

def generate_batch(n, seed=None):
    """Порция показаний: 5 смысловых зон, в каждой — случайный центр.

    seed=None — каждый вызов даёт новую порцию (новые центры);
    seed=<int> — воспроизводимая порция (используется в init_db.py).
    """
    rng = np.random.default_rng(seed)

    # центры — случайные точки внутри зон
    centers = np.array([
        (rng.uniform(*t_zone), rng.uniform(*h_zone))
        for t_zone, h_zone in ZONES
    ])

    labels = rng.integers(0, N_CLUSTERS, size=n)

    rows = []
    for k in labels:
        t_c, h_c = centers[k]
        t = rng.normal(t_c, 2.5)
        h = rng.normal(h_c, 6.0)
        drift = rng.uniform(-0.8, 0.8)
        t += drift
        h -= drift * 2.0
        t = float(np.clip(t, *T_RANGE))
        h = float(np.clip(h, *H_RANGE))
        rows.append((round(t, 2), round(h, 2)))
    return rows
