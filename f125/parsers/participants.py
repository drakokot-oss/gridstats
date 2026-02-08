HEADER_SIZE = 29
PARTICIPANT_STRIDE = 57
NAME_OFFSET = 7
NAME_LEN = 48

def parse_participants_tags(packet: bytes) -> dict:
    """
    Retorna:
      {
        "numActiveCars": int,
        "tagsByCarIdx": { "0": "TAG", "1": "TAG2", ... }
      }
    """
    if len(packet) < HEADER_SIZE + 1:
        return {"numActiveCars": 0, "tagsByCarIdx": {}}

    num_active = packet[HEADER_SIZE]
    base = HEADER_SIZE + 1

    tags_by_idx = {}
    for i in range(num_active):
        start = base + i * PARTICIPANT_STRIDE
        end = start + PARTICIPANT_STRIDE
        if end > len(packet):
            break

        name_bytes = packet[start + NAME_OFFSET : start + NAME_OFFSET + NAME_LEN]
        tag = name_bytes.split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip()
        if tag:
            tags_by_idx[str(i)] = tag

    return {"numActiveCars": num_active, "tagsByCarIdx": tags_by_idx}
