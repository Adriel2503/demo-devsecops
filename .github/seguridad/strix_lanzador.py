"""Abre Strix sin la precarga en segundo plano, que a veces falla al iniciar.

Es el mismo arreglo que ya usa repository/strix/scripts/run-pipeline.sh.
Si DEMO_MINUTOS tiene un numero mayor que 0, corta el escaneo al cumplirse, igual que Ctrl+C.
"""

import os
import signal
import sys
import threading
from pathlib import Path

import strix.llm.warmup as warmup

warmup.start_import_warmup = lambda *a, **k: None

from strix.interface.main import main  # noqa: E402


def cortar():
    Path("cortado.txt").write_text("Se corto por tiempo.\n", encoding="utf-8")
    signal.raise_signal(signal.SIGINT)


minutos = float(os.environ.pop("DEMO_MINUTOS", "0") or 0)
if minutos > 0:
    reloj = threading.Timer(minutos * 60, cortar)
    reloj.daemon = True
    reloj.start()

sys.argv[0] = "strix"
main()
