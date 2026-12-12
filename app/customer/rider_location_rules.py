"""Rider ki GPS location ke pure rules (Django / DB ke bina, taake tests asaani se chalein).

  point_problem(lat, lng, acc)   -> None ya wajah: 'bad_coords' | 'null_island' | 'low_accuracy'
  clean_motion(hdg, spd)         -> (heading 0..360 ya None, speed m/s ya None)  (-1 / NaN / ulta = None)
  haversine_m(lat1, lng1, lat2, lng2)
  is_jump(dist_m, dt_seconds)    -> True agar itne kam waqt mein itna fasla mumkin nahi (GPS jhatka)
  is_late(captured_ts, now_ts)   -> True agar point purani hai (offline queue / der se pahunchi): live map ko
                                    "taza" nahi dikhani chahiye
"""
import math

MAX_ACCURACY_M = 150.0        # isse kharab GPS (pehle 500 m thi) ignore
MAX_SPEED_MPS = 45.0          # ~160 km/h: isse tez = bike / gari ke liye namumkin
JUMP_MIN_METERS = 300.0       # chhote fasle ko jhatka na samjho
JUMP_FORCE_ACCEPT_AFTER = 3   # lagatar itne "jhatke" aayen to naya muqam asli maan lo (pehli point hi ghalat thi)
LATE_POINT_SECONDS = 30       # isse purani point live location overwrite nahi karti


def finite(v):
    """float ya None (NaN / inf / ghalat -> None)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def point_problem(lat, lng, acc=None):
    if lat is None or lng is None:
        return 'bad_coords'
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return 'bad_coords'
    if lat == 0 and lng == 0:
        return 'null_island'
    if acc is not None and acc > MAX_ACCURACY_M:
        return 'low_accuracy'
    return None


def clean_motion(hdg, spd):
    h = finite(hdg)
    if h is not None:
        h = None if h < 0 else h % 360.0
    s = finite(spd)
    if s is not None and (s < 0 or s > 100):
        s = None
    return h, s


def haversine_m(lat1, lng1, lat2, lng2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def is_jump(dist_m, dt_seconds):
    if dist_m < JUMP_MIN_METERS:
        return False
    return dist_m / max(float(dt_seconds), 1.0) > MAX_SPEED_MPS


def is_late(captured_ts, now_ts):
    return (now_ts - captured_ts) > LATE_POINT_SECONDS
