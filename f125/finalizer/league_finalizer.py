# src/f125/finalizer/league_finalizer.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


# ---- Simple mappings (V1). You can extend later without touching the schema. ----

SESSION_TYPE = {
    0: "Unknown",
    1: "Practice1",
    2: "Practice2",
    3: "Practice3",
    4: "ShortPractice",
    5: "Qualifying1",
    6: "Qualifying2",
    7: "Qualifying3",
    8: "ShortQualifying",
    9: "OneShotQualifying",
    10: "Race",
    11: "Race2",
    12: "TimeTrial",
    13: "Sprint",
}

WEATHER = {
    0: "Clear",
    1: "LightCloud",
    2: "Overcast",
    3: "LightRain",
    4: "HeavyRain",
    5: "Storm",
}

SAFETY_CAR_STATUS = {
    0: "NoSafetyCar",
    1: "FullSafetyCar",
    2: "VirtualSafetyCar",
}

EVENT_NAMES = {
    # keep minimal; you can extend with official list later
    "SSTA": "SessionStarted",
    "SEND": "SessionEnded",
    "LGOT": "LightsOut",
    "FTLP": "FastestLap",
    "RTMT": "Retirement",
    "SCAR": "SafetyCarDeployed",
    "VSCN": "VSCDeployed",
    "VSCE": "VSCEnded",
    "PENA": "PenaltyIssued",
}

# Track mapping: start with a small set; keep unknown if not mapped.
TRACKS = {
    # Example ids only; fill correctly from your own validation later
    # 0: "Melbourne",
    # 8: "Zandvoort",
}


def _label(mapping: dict, k: Optional[int], prefix: str) -> dict:
    if k is None:
        return {"id": None, "name": f"{prefix}(None)"}
    return {"id": int(k), "name": mapping.get(int(k), f"{prefix}({int(k)})")}


def _ms_to_str(ms: int) -> str:
    if not ms or ms <= 0:
        return ""
    total = ms / 1000.0
    m = int(total // 60)
    s = total - 60 * m
    return f"{m}:{s:06.3f}"


def _valid_flags_to_list(valid_flags: int) -> List[str]:
    # We don't assume exact bit meaning; we just expose both.
    # You can later refine mapping once confirmed.
    out = []
    if valid_flags == 0:
        out.append("Unknown")
        return out
    # common convention: bit0 valid; but keep defensive
    if valid_flags & 0x01:
        out.append("Valid")
    else:
        out.append("InvalidOrNotSet")
    return out


def _event_name(code: str) -> str:
    return EVENT_NAMES.get(code, f"UnknownEvent({code})")


def finalize_league_json(
    store_json: Dict[str, Any],
    source: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Transform SessionStore JSON into a front-ready schema:
    - enums -> {id, name}
    - lap times -> string format
    - driver laps sorted
    - results list (fallback from classification/position)
    - keeps rawSamples optionally (remove if you want smaller files)
    """

    capture = {
        "sessionUID": store_json.get("sessionUID", "unknown"),
        "startedAtMs": store_json.get("startedAtMs"),
        "endedAtMs": store_json.get("endedAtMs"),
        "source": source or {},
    }

    participants = store_json.get("data", {}).get("participants", []) or []
    sessions_in = store_json.get("data", {}).get("sessions", []) or []

    sessions_out = []

    for s in sessions_in:
        st_id = s.get("sessionType")
        track_id = s.get("trackId")
        weather_id = s.get("weather")

        safety = s.get("safety", {}) or {}
        sc_status_id = safety.get("status")

        # drivers
        drivers_out = {}
        drivers_in = s.get("drivers", {}) or {}

        # results fallback from "classification" (position/tag)
        classification = s.get("classification", []) or []
        results_out = []

        # build results from classification + best lap (if we can compute)
        # best lap: min lapTimeMs across driver laps
        best_by_tag = {}
        for tag, d in drivers_in.items():
            laps = d.get("laps", []) or []
            best_ms = None
            for lap in laps:
                ms = int(lap.get("lapTimeMs", 0) or 0)
                if ms > 0 and (best_ms is None or ms < best_ms):
                    best_ms = ms
            if best_ms:
                best_by_tag[tag] = best_ms

        for row in classification:
            tag = row.get("tag")
            pos = int(row.get("position", 0) or 0)
            if not tag or pos <= 0:
                continue
            best_ms = best_by_tag.get(tag)
            results_out.append({
                "position": pos,
                "tag": tag,
                "grid": None,           # we can fill once we decode packet 8 reliably
                "bestLapTimeMs": best_ms,
                "bestLapTime": _ms_to_str(best_ms) if best_ms else "",
                "totalTimeMs": None,    # fill later with packet 8 decode
                "totalTime": "",
                "pitStops": None,
                "status": "FinishedOrUnknown",
            })

        # drivers payload
        for tag, d in drivers_in.items():
            laps = d.get("laps", []) or []
            # ensure sorted by lapNumber
            laps_sorted = sorted(laps, key=lambda x: int(x.get("lapNumber", 0) or 0))

            laps_out = []
            for lap in laps_sorted:
                ms = int(lap.get("lapTimeMs", 0) or 0)
                s1 = int(lap.get("sector1Ms", 0) or 0)
                s2 = int(lap.get("sector2Ms", 0) or 0)
                s3 = int(lap.get("sector3Ms", 0) or 0)
                vf = int(lap.get("validFlags", 0) or 0)

                laps_out.append({
                    "lapNumber": int(lap.get("lapNumber", 0) or 0),
                    "lapTimeMs": ms,
                    "lapTime": lap.get("lapTime") or _ms_to_str(ms),
                    "sector1Ms": s1,
                    "sector2Ms": s2,
                    "sector3Ms": s3,
                    "valid": bool(vf & 0x01) if vf else False,
                    "flags": _valid_flags_to_list(vf),
                    "tsMs": lap.get("tsMs"),
                })

            # tyre stints
            tyre_out = []
            for st in (d.get("tyreStints", []) or []):
                ta = st.get("tyreActual")
                tv = st.get("tyreVisual")
                tyre_out.append({
                    "endLap": int(st.get("endLap", 0) or 0),
                    "tyreActualId": int(ta) if ta is not None else None,
                    "tyreActual": f"Tyre({ta})" if ta is not None else "Unknown",
                    "tyreVisualId": int(tv) if tv is not None else None,
                    "tyreVisual": f"Tyre({tv})" if tv is not None else "Unknown",
                })

            # timelines
            pit_tl = d.get("pitStops", []) or []
            pen_tl = d.get("penaltySnapshots", []) or []

            drivers_out[tag] = {
                "position": int(d.get("position", 0) or 0),
                "laps": laps_out,
                "tyreStints": tyre_out,
                "best": d.get("best", {}) or {},
                "pitStopsTimeline": pit_tl,
                "penaltiesTimeline": pen_tl,
            }

        # events
        events_out = []
        for ev in (s.get("events", []) or []):
            code = ev.get("code")
            if not code:
                continue
            events_out.append({
                "tsMs": ev.get("tsMs"),
                "code": code,
                "name": _event_name(code),
            })

        sessions_out.append({
            "sessionUID": s.get("sessionUID"),
            "sessionType": _label(SESSION_TYPE, st_id, "SessionType"),
            "track": _label(TRACKS, track_id, "Track"),
            "weather": _label(WEATHER, weather_id, "Weather"),
            "safetyCar": {
                "status": _label(SAFETY_CAR_STATUS, sc_status_id, "SafetyCar"),
                "fullDeploys": int(safety.get("fullDeploys", 0) or 0),
                "vscDeploys": int(safety.get("vscDeploys", 0) or 0),
            },
            "results": sorted(results_out, key=lambda x: x["position"]),
            "drivers": drivers_out,
            "events": events_out,
        })

    out = {
        "schemaVersion": "league-1.0",
        "game": "F1_25",
        "capture": capture,
        "participants": participants,
        "sessions": sessions_out,
    }

    # optional debug: keep packet counts + raw samples
    out["_debug"] = {
        "packetIdCounts": store_json.get("packetIdCounts", {}),
        "packetIdNames": store_json.get("packetIdNames", {}),
        "notes": store_json.get("notes", []),
        "rawSamples": store_json.get("rawSamples", {}),
    }

    return out