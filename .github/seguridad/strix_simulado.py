"""Resultado de mentira para probar el flujo del PR sin clave, sin Docker y sin gasto.

No analiza nada: solo mira si la rama trae el codigo de ejemplo con la falla y
escribe un resultado con el mismo formato que Strix.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

codigo, salida = Path(sys.argv[1]), Path(sys.argv[2])
ruta = codigo / "routes" / "recentProducts.ts"
lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
paquetes = json.loads((codigo / "package.json").read_text(encoding="utf-8"))["dependencies"]
ahora = datetime.now(timezone.utc).isoformat()
hallazgos = []


def agregar(titulo, severidad, descripcion, **extra):
    hallazgos.append(
        {
            "id": f"vuln-{len(hallazgos) + 1:04d}",
            "title": f"[SIMULADO] {titulo}",
            "severity": severidad,
            "timestamp": ahora,
            "description": f"Resultado simulado, no es un analisis real. {descripcion}",
            "target": "juice-shop",
            **extra,
        }
    )


fila = next((n for n, t in enumerate(lineas, 1) if "${name}" in t), None)
if fila:
    agregar(
        "Inyeccion SQL en GET /rest/products/recent",
        "critical",
        "El texto que escribe el usuario entra directo en la consulta.",
        cwe="CWE-89",
        finding_class="dynamic",
        code_locations=[{"file": "routes/recentProducts.ts", "start_line": fila, "end_line": fila}],
    )
if paquetes.get("luxon") == "1.28.0":
    agregar(
        "CVE-2023-22467 en luxon 1.28.0",
        "high",
        "La version agregada tiene una falla conocida.",
        cve="CVE-2023-22467",
        finding_class="dependency_cve",
        dependency_metadata={"package_name": "luxon", "installed_version": "1.28.0", "package_ecosystem": "npm"},
    )

salida.mkdir(parents=True)
(salida / "vulnerabilities.json").write_text(json.dumps(hallazgos, ensure_ascii=False, indent=2), encoding="utf-8")
(salida / "run.json").write_text(
    json.dumps(
        {
            "run_id": salida.name,
            "run_name": salida.name,
            "status": "completed",
            "start_time": ahora,
            "end_time": ahora,
            "scan_results": {"scan_completed": True},
            "llm_usage": {"cost": 0.0},
        },
        indent=2,
    ),
    encoding="utf-8",
)
print("Strix SIMULADO: no se uso IA ni saldo.")
