"""Crea el PDF de Strix sin abrir la pagina web y sin contrasena."""

import sys
from pathlib import Path

from strix.interface.viewer.report_pdf import generate_report_pdf

datos = generate_report_pdf(Path(sys.argv[1]))
Path(sys.argv[2]).write_bytes(datos)
print(f"PDF creado: {sys.argv[2]}")
