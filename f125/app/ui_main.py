# src/f125/app/ui_main.py
import sys
import socket
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QLineEdit, QFileDialog
)
from PySide6.QtCore import QObject, Signal, QTimer

from .controller import AppController


def get_local_ipv4() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "192.168.0.10"


class UiBus(QObject):
    status = Signal(str)
    light = Signal(bool)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Overtake Telemetry Collector (F1 25) - V1.0")
        self.setMinimumWidth(580)

        self.bus = UiBus()
        self.bus.status.connect(self.set_status)
        self.bus.light.connect(self.set_light)

        self.controller = AppController()
        self.controller.on_status = self.bus.status.emit
        self.controller.on_light = self.bus.light.emit

        self.mode = QComboBox()
        self.mode.addItems(["Modo PC (mesmo computador)", "Modo Console (PS5/Xbox na rede)"])
        self.mode.currentIndexChanged.connect(self.on_mode_change)

        self.ip_edit = QLineEdit("0.0.0.0")
        self.port_edit = QLineEdit("20777")
        self.out_edit = QLineEdit("output")

        self.pick_btn = QPushButton("Escolher pasta…")
        self.pick_btn.clicked.connect(self.pick_folder)

        self.connect_btn = QPushButton("Conectar")
        self.connect_btn.clicked.connect(self.on_connect)

        # Parar = parar + gerar JSON
        self.stop_btn = QPushButton("Parar (gera JSON)")
        self.stop_btn.clicked.connect(self.on_stop_and_export)
        self.stop_btn.setEnabled(False)

        self.light = QLabel("●")
        self.light.setStyleSheet("font-size: 28px; color: rgb(176,0,32);")

        self.hint = QLabel("")
        self.status = QLabel("Pronto. Selecione o modo e clique Conectar.")

        root = QVBoxLayout()

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Modo:"))
        row1.addWidget(self.mode)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Bind IP:"))
        row2.addWidget(self.ip_edit)
        row2.addWidget(QLabel("Porta:"))
        row2.addWidget(self.port_edit)
        root.addLayout(row2)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Saída:"))
        row3.addWidget(self.out_edit)
        row3.addWidget(self.pick_btn)
        root.addLayout(row3)

        row4 = QHBoxLayout()
        row4.addWidget(self.connect_btn)
        row4.addWidget(self.stop_btn)
        row4.addStretch()
        row4.addWidget(self.light)
        root.addLayout(row4)

        root.addWidget(self.hint)
        root.addWidget(self.status)
        self.setLayout(root)

        self.on_mode_change(0)

    def on_mode_change(self, idx: int):
        if idx == 0:
            self.ip_edit.setText("0.0.0.0")
            self.hint.setText("No jogo (PC): IP = 127.0.0.1 | Porta = 20777 (ou a que você escolher).")
        else:
            self.ip_edit.setText("0.0.0.0")
            local_ip = get_local_ipv4()
            self.hint.setText(f"No console: IP = {local_ip} | Porta = 20777. (PC e console na mesma rede)")

    def pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Escolher pasta de saída")
        if folder:
            self.out_edit.setText(folder)

    def on_connect(self):
        host = self.ip_edit.text().strip() or "0.0.0.0"
        port = int(self.port_edit.text().strip() or "20777")
        out_dir = self.out_edit.text().strip() or "output"

        self.controller.configure(host, port, out_dir)
        self.controller.start()

        self.stop_btn.setEnabled(True)
        self.connect_btn.setEnabled(False)
        self.set_status("Conectando... Abra uma sessão no F1 25 para começar a receber pacotes.")

    def on_stop_and_export(self):
        # evita clique duplo
        self.stop_btn.setEnabled(False)
        self.set_status("Finalizando... parando listener e gerando JSON (aguarde ~1s)")

        # 1) stop
        self.controller.stop()

        # 2) export após um pequeno delay (tempo do socket loop fechar)
        QTimer.singleShot(1200, self._export_after_stop)

    def _export_after_stop(self):
        try:
            path = self.controller.export_json()
            self.set_status(f"✅ JSON final gerado: {path}")
        except Exception as e:
            self.set_status(f"❌ Erro ao gerar JSON: {type(e).__name__}: {e}")
        finally:
            # libera um novo ciclo
            self.connect_btn.setEnabled(True)

    def set_light(self, ok: bool):
        if ok:
            self.light.setStyleSheet("font-size: 28px; color: rgb(27,138,47);")
        else:
            self.light.setStyleSheet("font-size: 28px; color: rgb(176,0,32);")

    def set_status(self, txt: str):
        self.status.setText(txt)


def run():
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run()
