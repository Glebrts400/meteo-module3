"""Климат-логика метеостанции"""
import random
import time
from flask import Blueprint, jsonify, request

climate_bp = Blueprint("climate", __name__)

# ===== Константы =====
TICK_SECONDS = 0.5
MAX_STEPS = 100
T_STEP = 0.2
H_STEP = 0.2
T_DECAY = 0.2
H_DECAY = 0.2
T_ROOM = 22.0
T_RANGE = (14.0, 36.0)
H_RANGE = (28.0, 78.0)
MANUAL_THRESHOLDS = {"tmin": 18.0, "tmax": 26.0, "hmin": 40.0, "hmax": 60.0}

# ===== Состояние =====
STATE = {
    "mode": "manual",
    "loads": {
        "conditioner": {"name": "Кондиционер", "on": False},
        "heater": {"name": "Обогреватель", "on": False},
        "humidifier": {"name": "Увлажнитель", "on": False},
    },
    "current_t": None,
    "current_h": None,
    "target_t": None,
    "target_h": None,
    "thresholds": {"tmin": 18.0, "tmax": 26.0, "hmin": 40.0, "hmax": 60.0},
    "last_tick": time.time(),
}


def _ensure_current():
    if STATE["current_t"] is None:
        STATE["current_t"] = random.uniform(*T_RANGE)
    if STATE["current_h"] is None:
        STATE["current_h"] = random.uniform(*H_RANGE)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _decay_t(t):
    if t > T_ROOM:
        return max(T_ROOM, t - T_DECAY)
    elif t < T_ROOM:
        return min(T_ROOM, t + T_DECAY)
    return t


def _step_manual():
    t = STATE["current_t"]
    h = STATE["current_h"]
    th = MANUAL_THRESHOLDS
    loads = STATE["loads"]
    if loads["conditioner"]["on"]:
        t -= T_STEP
        if t <= th["tmin"]:
            t = th["tmin"]
            loads["conditioner"]["on"] = False
    elif loads["heater"]["on"]:
        t += T_STEP
        if t >= th["tmax"]:
            t = th["tmax"]
            loads["heater"]["on"] = False
    else:
        t = _decay_t(t)
    if loads["humidifier"]["on"]:
        h += H_STEP
        if h >= th["hmax"]:
            h = th["hmax"]
            loads["humidifier"]["on"] = False
    else:
        h = max(th["hmin"], h - H_DECAY)
    STATE["current_t"] = _clamp(t, *T_RANGE)
    STATE["current_h"] = _clamp(h, *H_RANGE)


def _step_auto():
    t = STATE["current_t"]
    h = STATE["current_h"]
    th = STATE["thresholds"]
    loads = STATE["loads"]
    mid_t = (th["tmin"] + th["tmax"]) / 2
    mid_h = (th["hmin"] + th["hmax"]) / 2
    level_t = STATE["target_t"] if STATE["target_t"] is not None else mid_t
    level_h = STATE["target_h"] if STATE["target_h"] is not None else mid_h
    # ---- температура ----
    if t < th["tmin"]:
        loads["heater"]["on"] = True
        loads["conditioner"]["on"] = False
        t = min(t + T_STEP, th["tmin"])
        if t >= th["tmin"]:
            t = th["tmin"]
            loads["heater"]["on"] = False
    elif t > th["tmax"]:
        loads["conditioner"]["on"] = True
        loads["heater"]["on"] = False
        t = max(t - T_STEP, th["tmax"])
        if t <= th["tmax"]:
            t = th["tmax"]
            loads["conditioner"]["on"] = False
    elif t < level_t:
        loads["heater"]["on"] = True
        loads["conditioner"]["on"] = False
        t = min(t + T_STEP, level_t)
        if t >= level_t:
            t = level_t
            loads["heater"]["on"] = False
    elif t > level_t:
        loads["conditioner"]["on"] = True
        loads["heater"]["on"] = False
        t = max(t - T_STEP, level_t)
        if t <= level_t:
            t = level_t
            loads["conditioner"]["on"] = False
    else:
        # t == level_t: дрейф + прибор ВКЛ (готов греть на следующем тике)
        t = _decay_t(t)
        if t < level_t:
            loads["heater"]["on"] = True
            loads["conditioner"]["on"] = False
        elif t > level_t:
            loads["conditioner"]["on"] = True
            loads["heater"]["on"] = False
        else:
            loads["heater"]["on"] = False
            loads["conditioner"]["on"] = False
    # ---- влажность ----
    if h < th["hmin"]:
        loads["humidifier"]["on"] = True
        h = min(h + H_STEP, th["hmin"])
        if h >= th["hmin"]:
            h = th["hmin"]
            loads["humidifier"]["on"] = False
    elif h < level_h:
        loads["humidifier"]["on"] = True
        h = min(h + H_STEP, level_h)
        if h >= level_h:
            h = level_h
            loads["humidifier"]["on"] = False
    else:
        # h >= level_h: дрейф (падение) + прибор ВКЛ, если упало ниже
        h = h - H_DECAY
        if h < level_h:
            loads["humidifier"]["on"] = True
        else:
            loads["humidifier"]["on"] = False
    STATE["current_t"] = _clamp(t, *T_RANGE)
    STATE["current_h"] = _clamp(h, *H_RANGE)


def _apply_step():
    if STATE["mode"] == "manual":
        _step_manual()
    else:
        _step_auto()


def tick():
    _ensure_current()
    now = time.time()
    dt = now - STATE["last_tick"]
    steps = int(dt / TICK_SECONDS)
    if steps <= 0:
        return
    steps = min(steps, MAX_STEPS)
    for _ in range(steps):
        _apply_step()
    STATE["last_tick"] = now


@climate_bp.route("/climate")
def api_climate():
    tick()
    return jsonify({
        "mode": STATE["mode"],
        "current_t": round(STATE["current_t"], 1) if STATE["current_t"] is not None else None,
        "current_h": round(STATE["current_h"], 1) if STATE["current_h"] is not None else None,
        "target_t": STATE["target_t"],
        "target_h": STATE["target_h"],
        "loads": STATE["loads"],
        "thresholds": STATE["thresholds"],
    })


@climate_bp.route("/loads/<name>", methods=["POST"])
def api_loads_set(name):
    tick()
    if name not in STATE["loads"]:
        return jsonify({"error": "unknown load"}), 400
    if STATE["mode"] != "manual":
        return jsonify({"error": "loads are managed automatically in auto mode"}), 400
    data = request.get_json(silent=True) or {}
    on = bool(data.get("on", False))
    if on and name == "conditioner":
        STATE["loads"]["heater"]["on"] = False
    if on and name == "heater":
        STATE["loads"]["conditioner"]["on"] = False
    STATE["loads"][name]["on"] = on
    return jsonify(STATE["loads"][name])


@climate_bp.route("/target", methods=["POST"])
def api_target_set():
    tick()
    if STATE["mode"] != "auto":
        return jsonify({"ignored": True})
    data = request.get_json(silent=True) or {}
    th = STATE["thresholds"]
    if "target_t" in data and data["target_t"] is not None:
        target_t = float(data["target_t"])
        if not (th["tmin"] <= target_t <= th["tmax"]):
            return jsonify({
                "error": f"Целевая T должна быть в пределах {th['tmin']}–{th['tmax']} °C"
            }), 400
        STATE["target_t"] = target_t
    if "target_h" in data and data["target_h"] is not None:
        target_h = float(data["target_h"])
        if not (th["hmin"] <= target_h <= th["hmax"]):
            return jsonify({
                "error": f"Целевая H должна быть в пределах {th['hmin']}–{th['hmax']} %"
            }), 400
        STATE["target_h"] = target_h
    return jsonify({
        "target_t": STATE["target_t"],
        "target_h": STATE["target_h"],
    })


@climate_bp.route("/mode")
def api_mode():
    tick()
    return jsonify({"mode": STATE["mode"]})


@climate_bp.route("/mode", methods=["POST"])
def api_mode_set():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    if mode not in ("manual", "auto"):
        return jsonify({"error": "mode must be 'manual' or 'auto'"}), 400
    tick()
    STATE["mode"] = mode
    for n in STATE["loads"]:
        STATE["loads"][n]["on"] = False
    STATE["target_t"] = None
    STATE["target_h"] = None
    return jsonify({"mode": STATE["mode"]})


@climate_bp.route("/thresholds", methods=["POST"])
def api_thresholds():
    data = request.get_json(silent=True) or {}
    try:
        tmin = float(data["tmin"])
        tmax = float(data["tmax"])
        hmin = float(data["hmin"])
        hmax = float(data["hmax"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "все пороги должны быть числами"}), 400
    errors = []
    if not (0 <= tmin <= 50) or not (0 <= tmax <= 50):
        errors.append("Температура должна быть в диапазоне 0–50 °C")
    if not (20 <= hmin <= 80) or not (20 <= hmax <= 80):
        errors.append("Влажность должна быть в диапазоне 20–80 %")
    if tmin >= tmax:
        errors.append("Tmin должен быть меньше Tmax")
    if hmin >= hmax:
        errors.append("Hmin должен быть меньше Hmax")
    if errors:
        return jsonify({"errors": errors}), 400
    STATE["thresholds"] = {
        "tmin": tmin, "tmax": tmax,
        "hmin": hmin, "hmax": hmax,
    }
    return jsonify({
        "tmin": tmin, "tmax": tmax,
        "hmin": hmin, "hmax": hmax,
        "message": "Пороги приняты",
    })