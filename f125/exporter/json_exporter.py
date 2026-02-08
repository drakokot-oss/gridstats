from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional
import time
import orjson


# =========================
# Utils
# =========================

def _now_ms() -> int:
    return int(time.time() * 1000)


# =========================
# Data models
# =========================

@dataclass
class PacketSample:
    """
    Pequena amostra de um pacote UDP para debug/validação.
    """
    size: int
    hex16: str
    first24: List[int]


@dataclass
class CaptureReport:
    """
    Estrutura do JSON de captura do MVP.
    Esse é o artefato que depois será importado no site.
    """
    schemaVersion: str
    game: str
    startedAtMs: int
    endedAtMs: int
    sessionUID: Optional[int]

    # Contagem por tamanho de pacote (string -> int)
    packetSizeCounts: Dict[str, int]

    # Contagem por packetId (string -> int)
    packetIdCounts: Dict[str, int]

    # Mapa packetId -> nome humano
    packetIdNames: Dict[str, str]

    # Amostras agrupadas por packetId (string -> lista de PacketSample)
    samplesByPacketId: Dict[str, List[PacketSample]]

    # Observações / avisos coletados durante a captura
    notes: List[str]


# =========================
# Exporter
# =========================

def export_capture_report(
    report: CaptureReport,
    out_dir: str = "output"
) -> str:
    """
    Exporta o CaptureReport para JSON usando orjson.
    Retorna o caminho do arquivo gerado.
    """

    # Garante que o diretório existe
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    filename = f"capture_{report.sessionUID or 'unknown'}_{report.endedAtMs}.json"
    path = Path(out_dir) / filename

    # Converte dataclass (com aninhamentos) para dict puro
    payload = asdict(report)

    # Grava JSON formatado
    path.write_bytes(
        orjson.dumps(payload, option=orjson.OPT_INDENT_2)
    )

    return str(path)
