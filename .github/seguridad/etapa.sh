#!/usr/bin/env bash
# Uso: etapa.sh <pr|uat|preprod> <simulado|real>
# Variables: CODIGO (repositorio), SALIDA (reportes), BASE (solo en pr), LLM_API_KEY (solo en real)
# Salida: 0 = puede avanzar, 2 = bloqueado, 1 = incompleto o error
set -euo pipefail
etapa=$1 modo=$2
reglas=$(cd "$(dirname "$0")" && pwd)
PY=${PYTHON:-python}
MODELO=deepseek/deepseek-v4.1-flash
TOPE=2 # USD por corrida de Strix. Shannon no tiene tope.
URL=http://host.docker.internal:3000
mkdir -p "$SALIDA"
SALIDA=$(cd "$SALIDA" && pwd)

case "$etapa" in pr|uat|preprod) ;; *) echo "Etapa desconocida: $etapa" >&2; exit 1 ;; esac
case "$modo" in
  simulado) ;;
  real) [ -n "${LLM_API_KEY:-}" ] || { echo "Falta el secreto LLM_API_KEY." >&2; exit 1; } ;;
  *) echo "Modo desconocido: $modo" >&2; exit 1 ;;
esac

encender_app() {
  docker build -q -t demo-app "$CODIGO"
  docker run -d --name demo-app -p 3000:3000 demo-app >/dev/null
  for _ in $(seq 60); do
    if curl -fsS -o /dev/null http://localhost:3000/rest/admin/application-version 2>/dev/null; then return; fi
    sleep 2
  done
  echo "La app no respondio." >&2
  exit 1
}

# Las herramientas pueden escribir en la carpeta que revisan: trabajan sobre una copia.
copiar() { cp -a "$CODIGO" "$SALIDA/../copia-$1"; (cd "$SALIDA/../copia-$1" && pwd); }

escanear_strix() {
  local copia codigo=0; copia=$(copiar strix)
  (cd "$SALIDA" && STRIX_LLM="openrouter/$MODELO" STRIX_TELEMETRY=0 "$PY" "$reglas/strix_lanzador.py" \
    -n -t "$copia" --scan-mode quick --max-budget "$TOPE" \
    --instruction-file "$reglas/instrucciones.txt" "$@") || codigo=$?
  # 0 = sin hallazgos, 2 = con hallazgos. Otro codigo es un error.
  if [ "$codigo" -ne 0 ] && [ "$codigo" -ne 2 ]; then exit 1; fi
  strix=$(ls -d "$SALIDA"/strix_runs/*/ | head -1)
}

escanear_shannon() {
  local copia; copia=$(copiar shannon)
  mkdir -p "$SALIDA/shannon"
  SHANNON_AI_API_KEY="$LLM_API_KEY" SHANNON_AI_MODEL="openrouter:$MODELO" \
    npx -y @keygraph/shannon@3.7.0 start -u "$URL" -r "$copia" -w demo-uat -o "$SALIDA/shannon" --follow
  local ws="$HOME/.shannon/workspaces/demo-uat"
  shannon="$ws/.shannon/deliverables/report.json"
  cp "$ws/Security-Assessment-Report.pdf" "$SALIDA/Reporte_Shannon.pdf" || true
}

args=(--etapa "$etapa" --salida "$SALIDA")
strix='' shannon=''

if [ "$modo" = simulado ]; then
  case "$etapa" in
    pr)
      strix="$SALIDA/strix_runs/simulado"
      "$PY" "$reglas/strix_simulado.py" "$CODIGO" "$strix"
      args+=(--nota "SIMULADO: prueba del flujo. Ninguna IA reviso el codigo.") ;;
    uat)
      shannon="$reglas/ejemplos/shannon/report.json"
      cp "$reglas/ejemplos/shannon/Security-Assessment-Report.pdf" "$SALIDA/Reporte_Shannon.pdf" ;;
    preprod)
      strix="$reglas/ejemplos/strix" ;;
  esac
  if [ "$etapa" != pr ]; then
    args+=(--nota "SIMULADO: usa un reporte real del 23 de diciembre de 2026. No es un escaneo nuevo.")
  fi
else
  case "$etapa" in
    pr) escanear_strix --scope-mode diff --diff-base "$BASE" ;;
    uat) encender_app; escanear_shannon ;;
    preprod) encender_app; escanear_strix -t "$URL" --scope-mode full ;;
  esac
fi

if [ -n "$strix" ]; then
  args+=(--strix "$strix")
  "$PY" "$reglas/pdf_strix.py" "$strix" "$SALIDA/Reporte_Strix.pdf" || echo "Aviso: no se pudo crear el PDF de Strix."
fi
if [ -n "$shannon" ]; then args+=(--shannon "$shannon"); fi
if [ "$etapa" = pr ]; then args+=(--repo "$CODIGO" --base "$BASE"); fi
if [ "$etapa" = preprod ]; then args+=(--bloquear critical); fi

codigo=0
"$PY" "$reglas/evaluar.py" "${args[@]}" || codigo=$?
if [ -n "${GITHUB_STEP_SUMMARY:-}" ] && [ -f "$SALIDA/RESUMEN.md" ]; then cat "$SALIDA/RESUMEN.md" >> "$GITHUB_STEP_SUMMARY"; fi
exit "$codigo"
