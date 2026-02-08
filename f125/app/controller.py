# src/f125/app/controller.py
import threading
import time
import traceback
from pathlib import Path
import orjson

from ..udp_listener import run_udp_listener
from ..packets.header import parse_header
from .session_store import SessionStore


class AppController:
    def __init__(self):
        self.store = SessionStore()
        self._thread: threading.Thread | None = None
        self._stop_flag = False

        self.host = "0.0.0.0"
        self.port = 20777
        self.output_dir = "output"

        self.on_status = None  # set by UI (Qt signals)
        self.on_light = None

    def configure(self, host: str, port: int, output_dir: str):
        self.host = host
        self.port = port
        self.output_dir = output_dir

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self):
        if self.is_running():
            if self.on_status:
                self.on_status("Já está conectado/rodando.")
            return

        self._stop_flag = False
        self.store = SessionStore()

        def _listener():
            first_packet_seen = False
            pkt_count = 0
            window_start = time.time()
            last_packet_at = 0.0

            def safe_status(msg: str):
                if self.on_status:
                    self.on_status(msg)

            def safe_light(ok: bool):
                if self.on_light:
                    self.on_light(ok)

            def on_error(e: Exception):
                # erro em parsing/ingest: mostra na UI e segue rodando
                msg = f"❌ Erro ao processar pacote: {type(e).__name__}: {e}"
                safe_status(msg)
                print(msg)
                print(traceback.format_exc())

            try:
                safe_status("Conectando... Abra uma sessão no F1 25 para começar a receber pacotes.")
                safe_light(False)

                def on_packet(data: bytes, addr: tuple):
                    nonlocal first_packet_seen, pkt_count, window_start, last_packet_at

                    last_packet_at = time.time()

                    try:
                        h = parse_header(data)
                    except Exception:
                        return

                    # valida pacote do F1 25
                    if h.packet_format != 2025 or h.game_year != 25:
                        return

                    # ingest completo (header + payload)
                    try:
                        self.store.ingest(h, data)
                    except Exception as e:
                        on_error(e)
                        return

                    pkt_count += 1
                    now = time.time()

                    if not first_packet_seen:
                        first_packet_seen = True
                        safe_light(True)
                        safe_status(f"✅ Conectado — recebendo telemetria... (de {addr[0]}:{addr[1]})")

                    if now - window_start >= 1.0:
                        pps = pkt_count / (now - window_start)
                        pkt_count = 0
                        window_start = now
                        safe_light(True)
                        safe_status(f"✅ Conectado — {pps:.0f} pkt/s (último pacote há {int(now-last_packet_at)}s)")

                run_udp_listener(
                    host=self.host,
                    port=self.port,
                    on_packet=on_packet,
                    should_stop=lambda: self._stop_flag,
                    on_error=on_error
                )

                # saiu normalmente (stop manual)
                safe_status("Parado. Gerando JSON final...")
                safe_light(False)

            except Exception as e:
                safe_status(f"❌ Listener falhou: {type(e).__name__}: {e}")
                print(traceback.format_exc())
                safe_light(False)

        self._thread = threading.Thread(target=_listener, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_flag = True
        if self.on_status:
            self.on_status("Parando... (pode levar até ~1s)")

    def export_json(self) -> str:
        """
        Gera o JSON final a partir do SessionStore.
        OBS: este método é chamado pelo UI depois de dar stop e aguardar ~1s.
        """
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)

        # IMPORTANTÍSSIMO: aqui deve bater com o método final do seu SessionStore.
        # Se no seu SessionStore o método for outro nome, ajuste aqui.
        if hasattr(self.store, "to_league_json_final"):
            payload = self.store.to_league_json_final()
        else:
            payload = self.store.to_league_json()

        ts = payload.get("endedAtMs") or int(time.time() * 1000)
        filename = f"league_event_{ts}.json"
        path = Path(self.output_dir) / filename
        path.write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))
        return str(path)
