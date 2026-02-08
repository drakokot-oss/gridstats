# src/f125/exporter/league_exporter.py
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict

try:
    import orjson  # rápido
except Exception:  # fallback
    orjson = None

from ..app.session_store import SessionStore


def _now_ms() -> int:
    return int(time.time() * 1000)


def build_league_payload(store: SessionStore) -> Dict[str, Any]:
    out_sessions = []

    for sid, sess in store.sessions.items():
        meta = sess.sessionMeta or {}
        session_info = meta.get("session", {})
        weather = meta.get("weather", {})
        safety = meta.get("safety", {})

        # Drivers
        drivers_out = {}
        for tag, dr in sess.drivers.items():
            drivers_out[tag] = {
                "laps": dr.laps,
                "tyreStints": dr.tyreStints,
                "best": dr.best,
                "pitStops": dr.pitStops,
                "penaltySnapshots": dr.penaltySnapshots,
            }

        # Final classification (já vem com driverTag se tags existiam)
        final_cls = sess.finalClassification

        out_sessions.append({
            "sessionUID": sid,

            # IDs numéricos (o site mapeia para nomes)
            "sessionType": session_info.get("sessionType"),
            "trackId": session_info.get("trackId"),

            # clima + forecast
            "weather": {
                "current": (weather.get("current") or {}),
                "forecast": (weather.get("forecast") or []),
                "forecastAccuracy": weather.get("forecastAccuracy"),
            },

            # safety car e contadores
            "safety": {
                "safetyCarStatus": safety.get("safetyCarStatus"),
                "numSafetyCarPeriods": safety.get("numSafetyCarPeriods"),
                "numVirtualSafetyCarPeriods": safety.get("numVirtualSafetyCarPeriods"),
                "numRedFlagPeriods": safety.get("numRedFlagPeriods"),
            },

            "events": sess.events,
            "drivers": drivers_out,
            "finalClassification": final_cls,
        })

    payload = {
        "schemaVersion": "1.0-league",
        "game": "F1_25",
        "capturedAtMs": _now_ms(),
        "sessions": out_sessions,
    }
    return payload


def export_league_json(store: SessionStore, out_dir: str = "output", prefix: str = "league") -> Path:
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    # nome amigável: usa session_uid se tiver, senão unknown
    sid = str(store.session_uid or "unknown")
    ts = _now_ms()
    path = Path(out_dir) / f"{prefix}_{sid}_{ts}.json"

    payload = build_league_payload(store)

    if orjson:
        path.write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))
    else:
        import json
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return path
