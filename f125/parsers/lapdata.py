# src/f125/parsers/lapdata.py
import struct
from typing import List, Dict, Any, Optional

"""
Packet 2: Lap Data
Vamos parsear o bloco LapDataData por carro.

IMPORTANTE:
- Este parser precisa bater com o layout do F1 25.
- Como aqui usamos somente um subconjunto, mantemos o struct do bloco completo,
  mas você só consome os campos relevantes no SessionStore.
"""

# Header do packet (já vem separado no seu fluxo via parse_header)
# Aqui payload == pacote inteiro (inclui header). No seu store, você passa 'data' inteiro.
# Então precisamos pular header (24 bytes).
HEADER_SIZE = 24

# LapDataData (tamanho fixo) — manter coerente com o spec do F1 25.
# Em caso de divergência futura, a defesa é: checar comprimento antes.
#
# Observação: este layout é o "clássico" Codemasters F1 22-25, com pequenas mudanças.
# O essencial é manter o tamanho do bloco correto, senão explode.
#
# Para robustez, a gente não depende de offsets mágicos externos.
_LAP_STRUCT = struct.Struct(
    "<"     # little endian
    "I"     # m_lastLapTimeInMS
    "I"     # m_currentLapTimeInMS
    "H"     # m_sector1TimeInMS
    "H"     # m_sector2TimeInMS
    "f"     # m_lapDistance
    "f"     # m_totalDistance
    "f"     # m_safetyCarDelta
    "B"     # m_carPosition
    "B"     # m_currentLapNum
    "B"     # m_pitStatus
    "B"     # m_numPitStops
    "B"     # m_sector
    "B"     # m_currentLapInvalid
    "B"     # m_penalties
    "B"     # m_totalWarnings
    "B"     # m_cornerCuttingWarnings
    "B"     # m_numUnservedDriveThroughPens
    "B"     # m_numUnservedStopGoPens
    "B"     # m_gridPosition
    "B"     # m_driverStatus
    "B"     # m_resultStatus
    "B"     # m_pitLaneTimerActive
    "H"     # m_pitLaneTimeInLaneInMS
    "H"     # m_pitStopTimerInMS
    "B"     # m_pitStopShouldServePen
    "f"     # m_speedTrapFastestSpeed
    "B"     # m_speedTrapFastestLap
    "B"     # (padding / reserved)
)

NUM_CARS = 22

def parse_lapdata_packet(packet_bytes: bytes) -> List[Dict[str, Any]]:
    if len(packet_bytes) < HEADER_SIZE:
        return []

    payload = packet_bytes[HEADER_SIZE:]

    rows: List[Dict[str, Any]] = []
    block = _LAP_STRUCT.size

    needed = block * NUM_CARS
    if len(payload) < needed:
        # pacote truncado ou formato diferente
        return []

    for car_idx in range(NUM_CARS):
        off = car_idx * block
        chunk = payload[off:off+block]
        vals = _LAP_STRUCT.unpack(chunk)

        row = {
            "carIdx": car_idx,

            "lastLapTimeInMS": int(vals[0]),
            "currentLapTimeInMS": int(vals[1]),
            "sector1TimeInMS": int(vals[2]),
            "sector2TimeInMS": int(vals[3]),

            "carPosition": int(vals[7]),
            "currentLapNum": int(vals[8]),

            "pitStatus": int(vals[9]),
            "numPitStops": int(vals[10]),

            "currentLapInvalid": int(vals[12]),

            "penalties": int(vals[13]),
            "totalWarnings": int(vals[14]),
            "cornerCuttingWarnings": int(vals[15]),
            "unservedDriveThrough": int(vals[16]),
            "unservedStopGo": int(vals[17]),

            "driverStatus": int(vals[19]),
            "resultStatus": int(vals[20]),

            "pitLaneTimeInLaneInMS": int(vals[22]),
            "pitStopTimerInMS": int(vals[23]),
            "pitStopShouldServePen": int(vals[24]),
        }
        rows.append(row)

    return rows
