# src/f125/parsers/event.py
import struct
from typing import Optional, Dict, Any

_EVENT_CODE_STRUCT = struct.Struct("<4s")

def parse_event_code(payload: bytes) -> Optional[str]:
    """
    Compatibilidade com versões antigas do projeto.
    Retorna apenas o código do evento (ex: 'OVTK', 'SSTA', etc).
    """
    if not payload or len(payload) < 4:
        return None
    code_bytes = _EVENT_CODE_STRUCT.unpack_from(payload, 0)[0]
    code = code_bytes.decode("ascii", errors="ignore")
    # Ignorar BUTN (spam de botão)
    if code == "BUTN":
        return None
    return code

def parse_event_packet(payload: bytes) -> Optional[Dict[str, Any]]:
    """
    Versão nova: retorna código + dados específicos quando existirem.
    Ex:
      {"code":"OVTK","data":{"overtakerIdx":6,"overtakenIdx":1}}
    """
    code = parse_event_code(payload)
    if not code:
        return None

    data: Dict[str, Any] = {}

    # OVTK: overtakingVehicleIdx + beingOvertakenVehicleIdx (uint8, uint8)
    if code == "OVTK" and len(payload) >= 6:
        overtaker, overtaken = struct.unpack_from("<BB", payload, 4)
        data = {"overtakerIdx": int(overtaker), "overtakenIdx": int(overtaken)}

    return {"code": code, "data": data}
