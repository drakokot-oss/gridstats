# src/f125/app/session_store.py
import time
import base64
from dataclasses import dataclass, field
from collections import Counter
from typing import Dict, Optional, Any

from ..parsers.participants import parse_participants_tags
from ..parsers.event import parse_event_packet
from ..parsers.lapdata import parse_lapdata_packet
from ..parsers.session_history import parse_session_history_packet
from ..parsers.final_classification import parse_final_classification_packet


PACKET_NAMES = {
    0: "Motion",
    1: "Session",
    2: "LapData",
    3: "Event",
    4: "Participants",
    6: "CarTelemetry",
    7: "CarStatus",
    8: "FinalClassification",
    10: "CarDamage",
    11: "SessionHistory",
    12: "TyreSets",
    13: "MotionEx",
}

# RAW samples úteis pra decodificar (e debug)
# Você pediu explicitamente: salvar 1 e 11
RAW_WANTED = {1, 11, 8, 10, 12, 13}
RAW_MAX_BYTES = 4096

# Proteção contra arquivo gigante
MAX_EVENTS_PER_SESSION = 12000
MAX_PIT_CHANGES_PER_DRIVER = 500
MAX_PENALTY_SNAPSHOTS_PER_DRIVER = 4000

# Anti-spam simples de eventos (OVTK etc)
EVENT_DEDUPE_WINDOW_MS = 800  # se repetir mesmo evento com mesmos dados nessa janela, ignorar


def _now_ms() -> int:
    return int(time.time() * 1000)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _ms_to_str(ms: int) -> str:
    if ms <= 0:
        return ""
    total = ms / 1000.0
    m = int(total // 60)
    s = total - 60 * m
    return f"{m}:{s:06.3f}"


@dataclass
class DriverRun:
    tag: str
    carIdx: int

    # Fonte: SessionHistory (11) — snapshot consolidado
    laps: list[dict] = field(default_factory=list)        # [{lapNumber, lapTimeMs, sector1Ms, sector2Ms, sector3Ms, validFlags}]
    tyreStints: list[dict] = field(default_factory=list)
    best: dict = field(default_factory=dict)

    # Fonte: LapData (2) — mudanças (pit/penalty)
    pitStops: list[dict] = field(default_factory=list)
    penaltySnapshots: list[dict] = field(default_factory=list)

    # Estado pra detectar mudanças
    lastPitStatus: Optional[int] = None
    lastNumPitStops: Optional[int] = None

    lastPenalties: Optional[int] = None
    lastTotalWarnings: Optional[int] = None
    lastCornerWarnings: Optional[int] = None
    lastUnservedDT: Optional[int] = None
    lastUnservedSG: Optional[int] = None
    lastDriverStatus: Optional[int] = None
    lastResultStatus: Optional[int] = None

    # Controle anti-regravação do histórico
    lastHistoryHash: Optional[int] = None
    lastHistoryUpdateMs: int = 0

    # info simples pro front
    numPitStopsFinal: Optional[int] = None  # preenchido por FinalClassification quando existe


@dataclass
class SessionRun:
    sessionUID: str
    tagsByCarIdx: Dict[str, str] = field(default_factory=dict)   # str(carIdx) -> TAG
    drivers: Dict[str, DriverRun] = field(default_factory=dict)  # TAG -> DriverRun
    events: list[dict] = field(default_factory=list)             # eventos gerais

    # opcional (se parser futuro preencher)
    sessionMeta: dict = field(default_factory=dict)              # ex: trackId/weather/sessionType (se vier do packet 1)
    finalClassification: Optional[dict] = None                   # parse do packet 8 (se chegou)

    # dedupe de eventos
    _event_last_seen: Dict[str, int] = field(default_factory=dict)  # key->tsMs


@dataclass
class SessionStore:
    connected: bool = False
    started_at_ms: int = field(default_factory=_now_ms)
    last_packet_ms: int = 0

    packet_counts: Counter = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)

    # rawSamples[sessionUID][packetId] = {packetName,size,savedBytes,tsMs,b64}
    raw_samples: Dict[str, Dict[str, dict]] = field(default_factory=dict)

    # sessão por sessionUID do HEADER (não “fixa” globalmente!)
    sessions: Dict[str, SessionRun] = field(default_factory=dict)

    def _get_session(self, header) -> SessionRun:
        sid = str(header.session_uid or 0)
        if sid not in self.sessions:
            self.sessions[sid] = SessionRun(sessionUID=sid)
        return self.sessions[sid]

    def _ensure_driver(self, sess: SessionRun, car_idx: int) -> Optional[DriverRun]:
        tag = sess.tagsByCarIdx.get(str(car_idx))
        if not tag:
            return None
        if tag not in sess.drivers:
            sess.drivers[tag] = DriverRun(tag=tag, carIdx=car_idx)
        return sess.drivers[tag]

    def _save_raw_once(self, sess: SessionRun, sid: str, packet_id: int, payload: bytes, ts_ms: int):
        if packet_id not in RAW_WANTED:
            return
        pid = str(packet_id)
        if sid not in self.raw_samples:
            self.raw_samples[sid] = {}
        if pid in self.raw_samples[sid]:
            return
        clipped = payload[:RAW_MAX_BYTES]
        self.raw_samples[sid][pid] = {
            "packetName": PACKET_NAMES.get(packet_id, f"Unknown{packet_id}"),
            "size": len(payload),
            "savedBytes": len(clipped),
            "tsMs": ts_ms,
            "b64": _b64(clipped),
        }

    def ingest(self, header, packet_bytes: bytes):
        now_ms = _now_ms()
        self.last_packet_ms = now_ms
        self.connected = True
        self.packet_counts[header.packet_id] += 1

        sess = self._get_session(header)
        sid = sess.sessionUID

        # Salvar RAW (primeira ocorrência por sessão)
        self._save_raw_once(sess, sid, header.packet_id, packet_bytes, now_ms)

        # 4) Participants
        if header.packet_id == 4:
            parsed = parse_participants_tags(packet_bytes)
            tags = parsed.get("tagsByCarIdx", {})
            if tags:
                sess.tagsByCarIdx.update(tags)
            return

        # 3) Event
        if header.packet_id == 3:
            evt = parse_event_packet(packet_bytes[24:]) if len(packet_bytes) >= 24 else None
            # OBS: nosso parser de event trabalha no payload (sem header), por isso packet_bytes[24:].
            if not evt:
                return

            code = evt["code"]
            data = evt.get("data", {})

            # dedupe simples
            key = f"{code}:{data.get('overtakerIdx','')}:{data.get('overtakenIdx','')}"
            last_ts = sess._event_last_seen.get(key, 0)
            if now_ms - last_ts < EVENT_DEDUPE_WINDOW_MS:
                return
            sess._event_last_seen[key] = now_ms

            if len(sess.events) < MAX_EVENTS_PER_SESSION:
                sess.events.append({
                    "type": "EVENT",
                    "code": code,
                    "data": data,
                    "tsMs": now_ms
                })
            return

        # 11) SessionHistory — LAPS/SETORES CONSOLIDADOS
        if header.packet_id == 11:
            sh = parse_session_history_packet(packet_bytes)
            if not sh:
                return

            car_idx = int(sh["carIdx"])
            d = self._ensure_driver(sess, car_idx)
            if not d:
                return

            laps = sh.get("laps", [])
            # hash leve pra evitar reescrever igual toda hora
            h = hash((sh.get("numLaps", 0), tuple((x.get("lapTimeMs", 0) for x in laps[:40]))))
            if d.lastHistoryHash == h and (now_ms - d.lastHistoryUpdateMs) < 1200:
                return

            # snapshot consolidado (substitui)
            out_laps = []
            for lap in laps:
                lap_time_ms = int(lap.get("lapTimeMs", 0))
                if lap_time_ms <= 0:
                    continue
                out_laps.append({
                    "lapNumber": int(lap["lapNumber"]),
                    "lapTimeMs": lap_time_ms,
                    "lapTime": _ms_to_str(lap_time_ms),
                    "sector1Ms": int(lap.get("sector1Ms", 0)),
                    "sector2Ms": int(lap.get("sector2Ms", 0)),
                    "sector3Ms": int(lap.get("sector3Ms", 0)),
                    "validFlags": int(lap.get("validFlags", 0)),
                })

            d.laps = out_laps
            d.tyreStints = sh.get("tyreStints", [])
            d.best = sh.get("best", {})

            d.lastHistoryHash = h
            d.lastHistoryUpdateMs = now_ms
            return

        # 8) FinalClassification — Resultado final + pit count final
        if header.packet_id == 8:
            fc = parse_final_classification_packet(packet_bytes)
            if not fc:
                return
            sess.finalClassification = fc
            if len(sess.events) < MAX_EVENTS_PER_SESSION:
                sess.events.append({"type": "FINAL_CLASSIFICATION", "tsMs": now_ms})

            # preencher numPitStopsFinal por driver, se tagsByCarIdx já estiver mapeado
            try:
                rows = fc.get("classification") or fc.get("entries") or []
                for row in rows:
                    car_idx = int(row.get("carIdx", -1))
                    if car_idx < 0:
                        continue
                    d = self._ensure_driver(sess, car_idx)
                    if not d:
                        continue
                    if "numPitStops" in row:
                        d.numPitStopsFinal = int(row["numPitStops"])
            except Exception:
                pass
            return

        # 2) LapData — PIT + penalty snapshots (mudanças)
        if header.packet_id == 2:
            rows = parse_lapdata_packet(packet_bytes)
            if not rows:
                return

            for row in rows:
                car_idx = int(row["carIdx"])
                d = self._ensure_driver(sess, car_idx)
                if not d:
                    continue

                # PIT
                pit_status = int(row["pitStatus"])
                num_pit = int(row["numPitStops"])

                if d.lastPitStatus is None:
                    d.lastPitStatus = pit_status
                    d.lastNumPitStops = num_pit
                else:
                    if pit_status != d.lastPitStatus or num_pit != (d.lastNumPitStops or 0):
                        if len(d.pitStops) < MAX_PIT_CHANGES_PER_DRIVER:
                            d.pitStops.append({
                                "fromPitStatus": int(d.lastPitStatus),
                                "toPitStatus": pit_status,
                                "numPitStops": num_pit,
                                "laneTimeMs": int(row["pitLaneTimeInLaneInMS"]),
                                "stopTimeMs": int(row["pitStopTimerInMS"]),
                                "servePen": int(row.get("pitStopShouldServePen", 0)),
                                "tsMs": now_ms,
                            })
                        d.lastPitStatus = pit_status
                        d.lastNumPitStops = num_pit

                # Penalties / warnings
                pen = int(row["penalties"])
                tw = int(row.get("totalWarnings", 0))
                cw = int(row.get("cornerCuttingWarnings", 0))
                udt = int(row.get("unservedDriveThrough", 0))
                usg = int(row.get("unservedStopGo", 0))
                ds = int(row.get("driverStatus", 0))
                rs = int(row.get("resultStatus", 0))

                changed = (
                    d.lastPenalties is None or pen != d.lastPenalties or
                    d.lastTotalWarnings is None or tw != d.lastTotalWarnings or
                    d.lastCornerWarnings is None or cw != d.lastCornerWarnings or
                    d.lastUnservedDT is None or udt != d.lastUnservedDT or
                    d.lastUnservedSG is None or usg != d.lastUnservedSG or
                    d.lastDriverStatus is None or ds != d.lastDriverStatus or
                    d.lastResultStatus is None or rs != d.lastResultStatus
                )

                if changed and len(d.penaltySnapshots) < MAX_PENALTY_SNAPSHOTS_PER_DRIVER:
                    d.penaltySnapshots.append({
                        "penaltiesSec": pen,
                        "totalWarnings": tw,
                        "cornerWarnings": cw,
                        "unservedDriveThrough": udt,
                        "unservedStopGo": usg,
                        "driverStatus": ds,
                        "resultStatus": rs,
                        "tsMs": now_ms,
                    })

                    d.lastPenalties = pen
                    d.lastTotalWarnings = tw
                    d.lastCornerWarnings = cw
                    d.lastUnservedDT = udt
                    d.lastUnservedSG = usg
                    d.lastDriverStatus = ds
                    d.lastResultStatus = rs

            return

    # JSON FINAL (decodificado e pronto pro front)
    def to_league_json_final(self) -> dict:
        ended_at_ms = _now_ms()

        packet_id_counts = {str(k): int(v) for k, v in self.packet_counts.items()}
        packet_id_names = {str(k): PACKET_NAMES.get(k, f"Unknown{k}") for k in self.packet_counts.keys()}

        # participantes únicos
        seen = set()
        participants = []
        for sess in self.sessions.values():
            for tag in sess.tagsByCarIdx.values():
                if tag and tag not in seen:
                    seen.add(tag)
                    participants.append(tag)

        sessions_out = []
        for sid, sess in self.sessions.items():
            drivers_out: Dict[str, Any] = {}

            for tag, dr in sess.drivers.items():
                drivers_out[tag] = {
                    "laps": dr.laps,                 # SessionHistory (tem tempos + setores)
                    "tyreStints": dr.tyreStints,
                    "best": dr.best,
                    "pitStops": dr.pitStops,         # mudanças do pitStatus + timers
                    "penaltySnapshots": dr.penaltySnapshots,
                    "numPitStopsFinal": dr.numPitStopsFinal,
                }

            sessions_out.append({
                "sessionUID": sid,
                "events": sess.events,
                "finalClassification": sess.finalClassification,
                "drivers": drivers_out,
                # meta opcional (quando implementarmos parser do packet 1)
                "meta": sess.sessionMeta,
            })

        return {
            "schemaVersion": "1.0-final",
            "game": "F1_25",
            "startedAtMs": self.started_at_ms,
            "endedAtMs": ended_at_ms,
            "packetIdCounts": packet_id_counts,
            "packetIdNames": packet_id_names,
            "notes": self.notes[:500],
            "rawSamples": self.raw_samples,
            "data": {
                "participants": participants,
                "sessions": sessions_out
            }
        }
