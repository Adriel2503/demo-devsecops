"""Lee el resultado de Strix o Shannon y decide: APROBADO, BLOQUEADO, INFORMATIVO o INCOMPLETO.

Codigos de salida: 0 = puede avanzar, 2 = bloqueado, 1 = incompleto o error.
Un escaneo que no termino nunca sale como aprobado.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ORDEN = ["critical", "high", "medium", "low", "info"]
NOMBRE = {"critical": "Critica", "high": "Alta", "medium": "Media", "low": "Baja", "info": "Informativa"}
MARGEN = 5  # lineas de tolerancia alrededor de lo que cambio


def leer(ruta):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout


def lineas_cambiadas(repo, base):
    """Archivo -> lista de rangos (inicio, fin) agregados o modificados."""
    cambios, archivo = {}, None
    for linea in git(repo, "diff", "-U0", "--no-color", "--no-ext-diff", f"{base}...HEAD").splitlines():
        if linea.startswith("+++ "):
            archivo = linea[6:] if linea.startswith("+++ b/") else None
        elif linea.startswith("@@") and archivo:
            m = re.search(r"\+(\d+)(?:,(\d+))?", linea)
            inicio, total = int(m.group(1)), int(m.group(2) or 1)
            cambios.setdefault(archivo, []).append((inicio, inicio + max(total, 1) - 1))
    return cambios


def paquetes_cambiados(repo, base):
    """Paquetes npm agregados o con otra version en cualquier package-lock.json o package.json."""
    origen = git(repo, "merge-base", base, "HEAD").strip()

    def versiones(ref, ruta):
        try:
            datos = json.loads(git(repo, "show", f"{ref}:{ruta}"))
        except (subprocess.CalledProcessError, json.JSONDecodeError):
            return set()
        if "packages" in datos:
            return {(k.split("node_modules/")[-1], v.get("version")) for k, v in datos["packages"].items() if k}
        grupos = ("dependencies", "devDependencies", "optionalDependencies")
        return {(k, v) for g in grupos for k, v in datos.get(g, {}).items()}

    tocados = git(repo, "diff", "--name-only", f"{base}...HEAD").splitlines()
    nombres = set()
    for ruta in tocados:
        if ruta.split("/")[-1] in ("package-lock.json", "package.json"):
            nombres |= {n for n, _ in versiones("HEAD", ruta) - versiones(origen, ruta)}
    return nombres


def a_entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def origen_hallazgo(h, cambios, paquetes):
    """'cambio', 'anterior' o 'sin ubicar' (este ultimo se trata con prudencia)."""
    paquete = (h.get("dependency_metadata") or {}).get("package_name")
    if paquete:
        return "cambio" if paquete in paquetes else "anterior"
    lugares = h.get("code_locations") or []
    if not lugares:
        return "sin ubicar"
    dudoso = False
    for lugar in lugares:
        archivo = str(lugar.get("file") or "").replace("\\", "/")
        rangos = next((r for f, r in cambios.items() if archivo == f or archivo.endswith("/" + f)), None)
        if rangos is None:
            continue
        inicio = a_entero(lugar.get("start_line"))
        if inicio is None:
            dudoso = True
            continue
        fin = a_entero(lugar.get("end_line")) or inicio
        if any(inicio <= b + MARGEN and fin >= a - MARGEN for a, b in rangos):
            return "cambio"
    return "sin ubicar" if dudoso else "anterior"


def leer_strix(carpeta):
    corrida = leer(Path(carpeta) / "run.json")
    completo = corrida.get("status") == "completed" and bool(
        (corrida.get("scan_results") or {}).get("scan_completed")
    )
    ruta = Path(carpeta) / "vulnerabilities.json"
    hallazgos = leer(ruta) if ruta.exists() else []
    return {
        "herramienta": "Strix",
        "completo": completo,
        "estado": corrida.get("status"),
        "costo_usd": (corrida.get("llm_usage") or {}).get("cost"),
        "inicio": corrida.get("start_time"),
        "fin": corrida.get("end_time"),
        "hallazgos": hallazgos,
    }


def leer_shannon(archivo):
    datos = leer(archivo)
    cobertura = ((datos.get("report_meta") or {}).get("coverage") or {}).get("status")
    return {
        "herramienta": "Shannon",
        "completo": cobertura == "complete",
        "estado": cobertura,
        "costo_usd": None,
        "inicio": (datos.get("report_meta") or {}).get("assessment_date"),
        "fin": None,
        "hallazgos": datos.get("findings") or [],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--etapa", required=True, choices=["pr", "uat", "preprod"])
    p.add_argument("--strix", help="carpeta de la corrida de Strix")
    p.add_argument("--shannon", help="report.json de Shannon")
    p.add_argument("--repo", help="repositorio, para separar lo nuevo de lo anterior")
    p.add_argument("--base", help="rama o commit con el que se compara")
    p.add_argument("--bloquear", default="critical,high")
    p.add_argument("--nota", default="")
    p.add_argument("--salida", required=True)
    a = p.parse_args()

    fuentes = []
    if a.strix:
        fuentes.append(leer_strix(a.strix))
    if a.shannon:
        fuentes.append(leer_shannon(a.shannon))
    if not fuentes:
        p.error("falta --strix o --shannon")

    bloquean = {s.strip() for s in a.bloquear.split(",") if s.strip()}
    if bloquean - set(ORDEN):
        p.error(f"severidad desconocida en --bloquear: {bloquean - set(ORDEN)}")
    separar = bool(a.repo and a.base)
    cambios = lineas_cambiadas(a.repo, a.base) if separar else {}
    paquetes = paquetes_cambiados(a.repo, a.base) if separar else set()

    filas = []
    for f in fuentes:
        for h in f.pop("hallazgos"):
            sev = str(h.get("severity") or "").lower()
            origen = origen_hallazgo(h, cambios, paquetes) if separar else "app"
            filas.append(
                {
                    "herramienta": f["herramienta"],
                    "titulo": " ".join(str(h.get("title") or "Sin titulo").split()),
                    "severidad": sev if sev in ORDEN else "sin severidad",
                    "origen": origen,
                    # Una severidad desconocida bloquea: es mas seguro revisarla.
                    "bloquea": origen != "anterior" and (sev in bloquean or sev not in ORDEN),
                }
            )
    filas.sort(key=lambda x: (not x["bloquea"], ORDEN.index(x["severidad"]) if x["severidad"] in ORDEN else -1))

    completo = all(f["completo"] for f in fuentes)
    n_bloquean = sum(x["bloquea"] for x in filas)
    if a.etapa == "uat":
        for x in filas:
            x["bloquea"] = False
        n_bloquean = 0
        decision, codigo = ("INFORMATIVO", 0) if completo else ("INCOMPLETO", 1)
    elif n_bloquean:
        decision, codigo = "BLOQUEADO", 2
    elif not completo:
        decision, codigo = "INCOMPLETO", 1
    else:
        decision, codigo = "APROBADO", 0

    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    resultado = {
        "etapa": a.etapa,
        "decision": decision,
        "completo": completo,
        "bloquean": n_bloquean,
        "total": len(filas),
        "nota": a.nota,
        "corridas": fuentes,
        "hallazgos": filas,
    }
    (salida / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")

    titulo = {"pr": "Pull Request", "uat": "UAT", "preprod": "Pre-produccion"}[a.etapa]
    md = [f"# {titulo}: {decision}", ""]
    if a.nota:
        md += [f"> {a.nota}", ""]
    for f in fuentes:
        costo = f"{f['costo_usd']:.2f} USD" if isinstance(f["costo_usd"], (int, float)) else "ver el log"
        md.append(f"- **{f['herramienta']}**: {'completo' if f['completo'] else 'INCOMPLETO'}, costo {costo}")
    md += [f"- **Hallazgos:** {len(filas)}, de los cuales bloquean {n_bloquean}", ""]
    if separar:
        n = {o: sum(x["origen"] == o for x in filas) for o in ("cambio", "anterior", "sin ubicar")}
        md += [
            f"Del cambio: {n['cambio']}. Anteriores: {n['anterior']} (se informan, no bloquean). "
            f"Sin ubicar: {n['sin ubicar']} (se tratan como nuevos).",
            "",
        ]
    if filas:
        md += ["| Bloquea | Severidad | Origen | Herramienta | Hallazgo |", "|---|---|---|---|---|"]
        for x in filas:
            sev = NOMBRE.get(x["severidad"], x["severidad"])
            tit = x["titulo"].replace("|", "\\|")
            md.append(f"| {'SI' if x['bloquea'] else 'no'} | {sev} | {x['origen']} | {x['herramienta']} | {tit} |")
    (salida / "RESUMEN.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"{titulo}: {decision} | hallazgos {len(filas)} | bloquean {n_bloquean}")
    return codigo


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, AttributeError, TypeError, subprocess.CalledProcessError) as e:
        print(f"ERROR: no se pudo evaluar el resultado: {e}", file=sys.stderr)
        sys.exit(1)
