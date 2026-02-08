# src/f125/udp_listener.py
import socket
import traceback
from typing import Callable, Optional

def run_udp_listener(
    host: str,
    port: int,
    on_packet: Callable[[bytes, tuple], None],
    should_stop: Callable[[], bool],
    on_error: Optional[Callable[[Exception], None]] = None,
):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    # Evita alguns casos de "porta presa" após crash (Windows nem sempre resolve, mas ajuda)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        sock.bind((host, port))
        sock.settimeout(0.5)

        while not should_stop():
            try:
                data, addr = sock.recvfrom(4096)
                on_packet(data, addr)
            except socket.timeout:
                continue
            except Exception as e:
                if on_error:
                    on_error(e)
                else:
                    print("[UDP] on_packet error:", e)
                    print(traceback.format_exc())
                continue

    finally:
        try:
            sock.close()
        except Exception:
            pass
