from dataclasses import dataclass

@dataclass
class PacketHeader:
    packet_format: int
    game_year: int
    packet_version: int
    packet_id: int
    session_uid: int

def parse_header(data: bytes) -> PacketHeader:
    packet_format = data[0] | (data[1] << 8)
    game_year = data[2]
    packet_version = data[3]
    packet_id = data[6]  # VALIDADO no seu capture
    session_uid = int.from_bytes(data[7:15], "little", signed=False)

    return PacketHeader(
        packet_format=packet_format,
        game_year=game_year,
        packet_version=packet_version,
        packet_id=packet_id,
        session_uid=session_uid,
    )