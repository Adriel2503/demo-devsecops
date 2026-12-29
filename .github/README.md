# Demo DevSecOps en GitHub

Copia de [OWASP Juice Shop](https://github.com/juice-shop/juice-shop) v20.5.0 (licencia MIT), una tienda hecha con fallas a propósito. Sirve para mostrar revisiones de seguridad con IA dentro del desarrollo. **No la publiques como un sitio real.**

| Etapa | Cuándo corre | Quién revisa | Decisión |
|---|---|---|---|
| 1. Pull Request | Al abrir o actualizar un PR hacia `main` | Strix, solo el cambio | Falla si el cambio trae fallas críticas o altas |
| 2. UAT | Al unir el PR a `main` | Shannon, con la app encendida | Solo informa |
| 3. Pre-producción | Después de UAT | Strix, toda la app | Falla si queda una falla crítica |

## Modo simulado y modo real

Por defecto corre en **simulado**: no usa IA, no gasta y no necesita clave.

- El PR usa un resultado inventado, que solo reconoce las dos fallas de ejemplo.
- UAT y pre-producción usan reportes reales del 23 de diciembre de 2026.

Para el modo **real**:

1. **Settings > Secrets and variables > Actions > New repository secret**: crea `LLM_API_KEY` con la clave de OpenRouter.
2. Para UAT y pre-producción: pestaña **Actions > DevSecOps > Run workflow** y elige `real`.
3. Para los PR: en la pestaña **Variables** crea `MODO_SEGURIDAD` con el valor `real`. Ojo: desde ahí **cada PR y cada unión a main gasta saldo**.

Strix tiene un tope de 2 USD por corrida. Shannon no tiene tope: la vez pasada costó 2.48 USD.

## Cómo mostrar la demo

1. Abre un PR de `feature/busqueda` hacia `main`. La revisión sale en rojo: BLOQUEADO.
2. Abre otro PR de `feature/busqueda-corregida` hacia `main`. Sale en verde: APROBADO.
3. Únelo. En **Actions** corren UAT y pre-producción.
4. Pre-producción sale en rojo. Es lo esperado: Juice Shop trae fallas críticas propias.

## Dónde están los reportes

En **Actions**, abre la corrida. El resumen aparece en la página y los PDF se descargan abajo, en **Artifacts**.

## Para que GitHub impida unir un PR en rojo

**Settings > Rules > Rulesets**: crea una regla para `main` que exija la revisión `1. Pull Request`. En repositorios privados requiere un plan de pago.

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `workflows/devsecops.yml` | Cuándo corre cada etapa |
| `seguridad/etapa.sh` | Pasos de cada etapa, topes y modelo de IA |
| `seguridad/evaluar.py` | Decide con reglas fijas |
| `seguridad/pdf_strix.py` | Crea el PDF de Strix |
| `seguridad/ejemplos` | Reportes del modo simulado |
