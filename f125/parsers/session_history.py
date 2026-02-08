# src/f125/parsers/session_history.py
import struct
from typing import Dict, Any, List, Optional

HEADER_SIZE = 24

# PacketSessionHistoryData:
# uint8  m_carIdx
# uint8  m_numLaps
# uint8  m_numTyreStints
# uint8  m_bestLapTimeLapNum
# uint8  m_bestSector1LapNum
# uint8  m_bestSector2LapNum
# uint8  m_bestSector3LapNum
# uint8  m_padding
_SH_HEADER = struct.Struct("<8B")

# LapHistoryData por volta:
# uint32 lapTimeInMS
# uint16 sector1TimeMSPart
# uint8  sector1TimeMinutesPart
# uint16 sector2TimeMSPart
# uint8  sector2TimeMinutesPart
# uint16 sector3TimeMSPart
# uint8  sector3TimeMinutesPart
# uint8  lapValidBitFlags
_LAP_HIST = struct.Struct("<I H B H B H B B")

# TyreStintHistoryData:
# uint8 endLap
# uint8 tyreActualCompound
# uint8 tyreVisualCompound
# uint8 padding
_TYRE_STINT = struct.Struct("<4B")

def _sect_ms(ms_part: int, min_part: int) -> int:
    # total = minutesPart * 60000 + msPart
    return int(min_part) * 60000 + int(ms_part)

def parse_session_history_packet(packet_bytes: bytes) -> Optional[Dict[str, Any]]:
    if len(packet_bytes) < HEADER_SIZE + _SH_HEADER.size:
        return None

    payload = packet_bytes[HEADER_SIZE:]

    (
        car_idx,
        num_laps,
        num_stints,
        best_lap_lapnum,
        best_s1_lapnum,
        best_s2_lapnum,
        best_s3_lapnum,
        _pad,
    ) = _SH_HEADER.unpack_from(payload, 0)

    # Em seguida vem:
    # LapHistoryData[100]
    # TyreStintHistoryData[8]
    off = _SH_HEADER.size

    laps: List[Dict[str, Any]] = []
    for i in range(100):
        if off + _LAP_HIST.size > len(payload):
            break
        (
            lap_time_ms,
            s1_ms_part, s1_min_part,
            s2_ms_part, s2_min_part,
            s3_ms_part, s3_min_part,
            valid_flags,
        ) = _LAP_HIST.unpack_from(payload, off)
        off += _LAP_HIST.size

        if lap_time_ms <= 0:
            continue

        laps.append({
            "lapNumber": i + 1,
            "lapTimeMs": int(lap_time_ms),
            "sector1Ms": _sect_ms(s1_ms_part, s1_min_part),
            "sector2Ms": _sect_ms(s2_ms_part, s2_min_part),
            "sector3Ms": _sect_ms(s3_ms_part, s3_min_part),
            "validFlags": int(valid_flags),
        })

    tyre_stints: List[Dict[str, Any]] = []
    for stint_idx in range(8):
        if off + _TYRE_STINT.size > len(payload):
            break
        end_lap, tyre_actual, tyre_visual, _p = _TYRE_STINT.unpack_from(payload, off)
        off += _TYRE_STINT.size

        if end_lap == 0 and tyre_actual == 0 and tyre_visual == 0:
            continue

        tyre_stints.append({
            "stintIndex": stint_idx,
            "endLap": int(end_lap),
            "tyreActual": int(tyre_actual),
            "tyreVisual": int(tyre_visual),
        })

    return {
        "carIdx": int(car_idx),
        "numLaps": int(num_laps),
        "laps": laps[: int(num_laps) if num_laps > 0 else len(laps)],
        "tyreStints": tyre_stints,
        "best": {
            "bestLapTimeLapNum": int(best_lap_lapnum),
            "bestSector1LapNum": int(best_s1_lapnum),
            "bestSector2LapNum": int(best_s2_lapnum),
            "bestSector3LapNum": int(best_s3_lapnum),
        }
    }
