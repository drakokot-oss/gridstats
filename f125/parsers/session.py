# src/f125/parsers/session.py
import struct

# Baseado no layout clássico dos packets F1 (pode haver variações pequenas),
# então fazemos leitura DEFENSIVA por offsets e checamos tamanho.

def parse_session_packet(data: bytes) -> dict | None:
    try:
        # header (24 bytes) + payload
        payload = data[24:]
        if len(payload) < 20:
            return None

        # Em specs anteriores:
        # weather (uint8) offset 0
        # trackTemperature (int8) offset 1
        # airTemperature (int8) offset 2
        # totalLaps (uint8) offset 3
        # trackLength (uint16) offset 4
        # sessionType (uint8) offset 6
        # trackId (int8/uint8) offset 7
        # safetyCarStatus (uint8) offset ~17 (varia conforme versão)
        weather = payload[0]
        session_type = payload[6]
        track_id = payload[7]

        safety = None
        # tenta alguns offsets comuns (defensivo)
        for off in (17, 18, 19, 20, 21, 22):
            if len(payload) > off:
                v = payload[off]
                # 0/1/2 costuma ser SC status
                if v in (0, 1, 2):
                    safety = v
                    break

        return {
            "weather": int(weather),
            "sessionType": int(session_type),
            "trackId": int(track_id),
            "safetyCarStatus": int(safety) if safety is not None else None,
        }
    except Exception:
        return None
