"""Monta una página HTML con el log y el informe que imprime el analizador.

Uso:
    python generar_informe.py [log] [destino]    # por defecto: ejemplo.log -> informe.html

El informe no se copia a mano: la página llama a las mismas funciones que usa la
CLI (`formatear`, `a_json`), así que los dos paneles y la terminal salen del mismo
sitio. El texto de la página se deriva del reporte, no de constantes: con cualquier
log cambia lo que cambia el informe.
"""
import html
import sys
from pathlib import Path

from analizador_logs import analizar_archivo, a_json, formatear, parsear_linea

CSS = """
/* Hallmark v2.0.0 - build ligero - forma: two-pane workbench - tema: custom, terminal técnico oscuro
   - material: real (307 líneas de ejemplo.log e informe del analizador) - fotos: ninguna - waivers: ninguno
   Crítica: el log es el dato y se lleva la mitad ancha; el informe acompaña sin competir con él. */
:root {
  --fondo: #0e1116;
  --surface: #141a21;
  --surface-alta: #1b232c;
  --borde: #27313c;
  --texto: #d8dfe7;
  --texto-suave: #8b98a6;
  --acento: #e2a03f;
  --acento-suave: rgba(226, 160, 63, 0.10);
  --alerta: #e0736b;
  --alerta-suave: rgba(224, 115, 107, 0.10);
  --mono: ui-monospace, "Cascadia Mono", "JetBrains Mono", Consolas, "Liberation Mono", monospace;
  --sans: system-ui, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  --radio: 10px;
  --radio-sm: 6px;
  --hueco: 18px;
}

* { box-sizing: border-box; }
html, body { overflow-x: clip; }
body {
  margin: 0;
  background: var(--fondo);
  color: var(--texto);
  font-family: var(--sans);
  font-size: 16px;
  line-height: 1.5;
}

.envoltura {
  max-width: 1440px;
  margin: 0 auto;
  padding: 28px 24px 40px;
}

.cabecera { border-bottom: 1px solid var(--borde); padding-bottom: 18px; }
.cabecera h1 {
  margin: 0;
  font-family: var(--mono);
  font-size: 1.45rem;
  font-weight: 600;
  overflow-wrap: break-word;
  min-width: 0;
}
.cabecera p { margin: 6px 0 0; color: var(--texto-suave); max-width: 68ch; }

.leyenda { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--borde);
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 0.85rem;
  color: var(--texto-suave);
  background: var(--surface);
}
.chip::before { content: ""; width: 10px; height: 10px; border-radius: 3px; background: var(--texto-suave); }
.chip.mal::before { background: var(--alerta); }
.chip.raf::before { background: var(--acento); }

.paneles {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: var(--hueco);
  margin-top: var(--hueco);
  align-items: start;
}

.panel {
  background: var(--surface);
  border: 1px solid var(--borde);
  border-radius: var(--radio);
  min-width: 0;
}
.panel > h2 {
  margin: 0;
  padding: 12px 16px;
  font-family: var(--mono);
  font-size: 0.95rem;
  font-weight: 600;
  border-bottom: 1px solid var(--borde);
  color: var(--texto);
}
.panel > h2 span { color: var(--texto-suave); font-weight: 400; }

.log {
  list-style: none;
  margin: 0;
  padding: 6px 0;
  max-height: 72vh;
  overflow: auto;
  font-family: var(--mono);
  font-size: 13px;
  line-height: 1.55;
}
.log li {
  display: grid;
  grid-template-columns: 3.4em minmax(0, 1fr) auto;
  gap: 10px;
  padding: 1px 14px 1px 0;
  border-left: 2px solid transparent;
  align-items: baseline;
}
.log li.mal { background: var(--alerta-suave); border-left-color: var(--alerta); }
.log li.raf { background: var(--acento-suave); border-left-color: var(--acento); }
.log .num { color: var(--texto-suave); text-align: right; font-variant-numeric: tabular-nums; }
.log code { white-space: pre; overflow-wrap: anywhere; color: var(--texto); }
.log li.mal code { color: var(--alerta); }
.log li.raf code { color: var(--acento); }
.etiqueta {
  font-family: var(--sans);
  font-size: 0.72rem;
  color: var(--texto-suave);
  white-space: nowrap;
}

.informe { padding: 14px 16px 16px; }
.informe pre {
  margin: 0;
  overflow-x: auto;
  font-family: var(--mono);
  font-size: 13px;
  line-height: 1.55;
  color: var(--texto);
}
.informe details {
  margin-top: 16px;
  border-top: 1px solid var(--borde);
  padding-top: 12px;
}
.informe summary {
  cursor: pointer;
  color: var(--acento);
  font-size: 0.9rem;
  border-radius: var(--radio-sm);
}
.informe summary:focus-visible { outline: 2px solid var(--acento); outline-offset: 3px; }
.informe details[open] summary { margin-bottom: 10px; }

.nota {
  margin-top: var(--hueco);
  color: var(--texto-suave);
  font-size: 0.9rem;
  max-width: 90ch;
}
.nota code { font-family: var(--mono); font-size: 0.85em; color: var(--texto); }

@media (max-width: 1080px) {
  .paneles { grid-template-columns: minmax(0, 1fr); }
  .log { max-height: 60vh; }
}

@media (prefers-reduced-motion: reduce) {
  * { animation: none !important; transition: none !important; }
}
"""


def _hora(dt):
    """HH:MM:SS.mmm, igual que en el informe de texto."""
    return f"{dt:%H:%M:%S}.{dt.microsecond // 1000:03d}"


def _lineas_log(lineas, parseadas, en_rafaga):
    """Un <li> por línea del log, marcado si es malformada o cae en una ráfaga."""
    filas = []
    for indice, linea in enumerate(lineas):
        clases = []
        if parseadas[indice] is None:
            clases.append("mal")
        if indice in en_rafaga:
            clases.append("raf")
        if parseadas[indice] is None:
            etiqueta = '<span class="etiqueta">malformada</span>'
        elif indice in en_rafaga:
            etiqueta = f'<span class="etiqueta">{html.escape(en_rafaga[indice]["ip"])}</span>'
        else:
            etiqueta = ""
        filas.append(
            f'      <li class="{" ".join(clases)}">'
            f'<span class="num">{indice + 1}</span>'
            f'<code>{html.escape(linea) or "&nbsp;"}</code>'
            f'{etiqueta}</li>'
        )
    return "\n".join(filas)


def construir_html(log):
    """La página completa (fragmento HTML) para el log dado."""
    ruta = Path(log)
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    parseadas = [parsear_linea(linea) for linea in lineas]
    reporte = analizar_archivo(ruta)

    en_rafaga = {}
    for rafaga in reporte["rafagas"]:
        for indice, peticion in enumerate(parseadas):
            if (
                peticion
                and peticion["ip"] == rafaga["ip"]
                and rafaga["inicio"] <= peticion["fecha"] <= rafaga["fin"]
            ):
                en_rafaga[indice] = rafaga

    nombre = html.escape(ruta.name)
    informe_texto = html.escape(formatear(reporte))
    informe_json = html.escape(a_json(reporte, str(ruta)))
    malformadas = reporte["malformadas"]
    totales = reporte["total"]
    validas = reporte["validas"]

    if reporte["rafagas"]:
        rafaga = reporte["rafagas"][0]
        resumen = (
            f"{totales} líneas: {validas} válidas, {malformadas} malformadas y una "
            f"ráfaga por encima del umbral: {rafaga['peticiones']} peticiones de "
            f"{html.escape(rafaga['ip'])} entre las {_hora(rafaga['inicio'])} y las "
            f"{_hora(rafaga['fin'])}."
        )
    else:
        resumen = (
            f"{totales} líneas: {validas} válidas, {malformadas} malformadas y "
            f"ninguna IP por encima del umbral."
        )

    por_ip = {rafaga["ip"] for rafaga in reporte["rafagas"]}
    sin_rafaga = [(ip, veces) for ip, veces in reporte["top_ips"] if ip not in por_ip]
    if sin_rafaga:
        listado = ", ".join(f"{html.escape(ip)} ({veces})" for ip, veces in sin_rafaga)
        nota_ips = (f" Del top de IPs, {listado} no superan el umbral en una ventana "
                    f"de {reporte['ventana_s']:g} s.")
    else:
        nota_ips = ""

    return f"""<style>{CSS}</style>
<div class="envoltura">
  <header class="cabecera">
    <h1>{nombre} &middot; analizador de logs</h1>
    <p>{resumen}</p>
    <div class="leyenda">
      <span class="chip">línea válida</span>
      <span class="chip mal">malformada</span>
      <span class="chip raf">dentro de la ráfaga</span>
    </div>
  </header>

  <main class="paneles">
    <section class="panel">
      <h2>Log de ejemplo <span>&middot; {totales} líneas, en el orden del fichero</span></h2>
      <ol class="log">
{_lineas_log(lineas, parseadas, en_rafaga)}
      </ol>
    </section>

    <section class="panel">
      <h2>Informe <span>&middot; &gt;{reporte["umbral"]} peticiones en {reporte["ventana_s"]:g} s</span></h2>
      <div class="informe">
        <pre>{informe_texto}</pre>
        <details>
          <summary>Ver el mismo informe en JSON</summary>
          <pre>{informe_json}</pre>
        </details>
      </div>
    </section>
  </main>

  <p class="nota">Los dos paneles salen del mismo fichero y del mismo código: el log es
  <code>{nombre}</code> tal cual y el informe es lo que imprime
  <code>python analizador_logs.py {nombre}</code>. Las {malformadas} líneas malformadas
  son las del generador que no casan con el patrón Common Log.{nota_ips}</p>
</div>
"""


def main(argv):
    log = argv[1] if len(argv) > 1 else "ejemplo.log"
    destino = argv[2] if len(argv) > 2 else "informe.html"
    pagina = construir_html(log)
    Path(destino).write_text(pagina, encoding="utf-8")
    print(f"{destino} escrito ({len(pagina)} caracteres)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))