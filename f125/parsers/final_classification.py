# src/f125/parsers/final_classification.py
import struct
from typing import Dict, Any, List, Optional

HEADER_SIZE = 24

# PacketFinalClassificationData:
# uint8 m_numCars
_PFC_HEADER = struct.Struct("<B")

# FinalClassificationData (por carro)
# uint8 position
# uint8 numLaps
# uint8 gridPosition
# uint8 points
# uint8 numPitStops
# uint8 resultStatus
# float totalRaceTime
# uint8 penaltiesTime
# uint8 numPenalties
# uint8 numTyreStints
# uint8 bestLapTimeLapNum
# uint16 bestLapTimeInMS
# uint8 bestSector1LapNum
# uint16 bestSector1TimeInMS
# uint8 bestSector2LapNum
# uint16 bestSector2TimeInMS
# uint8 bestSector3LapNum
# uint16 bestSector3TimeInMS
# uint8 numWarnings
# uint8 numPenaltyPoints
# uint8 numDriveThroughPens
# uint8 numStopGoPens
# uint8 resultReason
# uint16 bestLapTimeMinutesPart (se existir em versões futuras — aqui não usamos)
_FC_ROW = struct.Struct("<6B f 3B B H B H B H B H 4B B")

def parse_final_classification_packet(packet_bytes: bytes) -> Optional[Dict[str, Any]]:
    if len(packet_bytes) < HEADER_SIZE + _PFC_HEADER.size:
        return None

    payload = packet_bytes[HEADER_SIZE:]
    num_cars = _PFC_HEADER.unpack_from(payload, 0)[0]
    num_cars = int(num_cars)

    off = _PFC_HEADER.size
    rows: List[Dict[str, Any]] = []

    for car_idx in range(min(num_cars, 22)):
        if off + _FC_ROW.size > len(payload):
            break
        vals = _FC_ROW.unpack_from(payload, off)
        off += _FC_ROW.size

        rows.append({
            "carIdx": car_idx,
            "position": int(vals[0]),
            "numLaps": int(vals[1]),
            "gridPosition": int(vals[2]),
            "points": int(vals[3]),
            "numPitStops": int(vals[4]),
            "resultStatus": int(vals[5]),
            "totalRaceTimeSec": float(vals[6]),
            "penaltiesTimeSec": int(vals[7]),
            "numPenalties": int(vals[8]),
            "numTyreStints": int(vals[9]),
            "bestLapTimeLapNum": int(vals[10]),
            "bestLapTimeMs": int(vals[11]),
            "bestSector1LapNum": int(vals[12]),
            "bestSector1TimeMs": int(vals[13]),
            "bestSector2LapNum": int(vals[14]),
            "bestSector2TimeMs": int(vals[15]),
            "bestSector3LapNum": int(vals[16]),
            "bestSector3TimeMs": int(vals[17]),
            "numWarnings": int(vals[18]),
            "numPenaltyPoints": int(vals[19]),
            "numDriveThroughPens": int(vals[20]),
            "numStopGoPens": int(vals[21]),
            "resultReason": int(vals[22]),
        })

    return {"numCars": num_cars, "classification": rows}
