"""Analiza un log en formato Apache Common Log e imprime un informe por consola.

Uso:
    python analizador_logs.py [ruta] [--umbral N] [--ventana SEGUNDOS]
                              # por defecto: ejemplo.log, umbral 30, ventana 60 s
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime

PATRON = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<fecha>[^\]]+)\] '
    r'"(?P<metodo>[A-Z]+) (?P<ruta>\S+) HTTP/[\d.]+" '
    r'(?P<estado>\d{3}) (?P<bytes>\d+)$'
)
FORMATO_FECHA = "%d/%b/%Y:%H:%M:%S %z"
FORMATO_FECHA_MS = "%d/%b/%Y:%H:%M:%S.%f %z"
FORMATOS_FECHA = (FORMATO_FECHA, FORMATO_FECHA_MS)

VENTANA_S = 60
UMBRAL = 30
TOP_N = 5


def parsear_linea(linea):
    """Devuelve un dict con los campos de la petición, o None si no parsea."""
    match = PATRON.match(linea)
    if not match:
        return None
    for formato in FORMATOS_FECHA:
        try:
            fecha = datetime.strptime(match.group("fecha"), formato)
            break
        except ValueError:
            pass
    else:
        return None
    return {
        "ip": match.group("ip"),
        "fecha": fecha,
        "metodo": match.group("metodo"),
        "ruta": match.group("ruta"),
        "estado": int(match.group("estado")),
        "bytes": int(match.group("bytes")),
    }


def detectar_rafagas(por_ip, umbral=UMBRAL, ventana=VENTANA_S):
    """IPs con más de `umbral` peticiones en cualquier ventana de `ventana` segundos.

    Ventana deslizante de dos punteros sobre las marcas de tiempo ordenadas.
    """
    rafagas = []
    for ip, peticiones in por_ip.items():
        fechas = sorted(p["fecha"] for p in peticiones)
        mejor = None
        ini = 0
        for fin, actual in enumerate(fechas):
            while (actual - fechas[ini]).total_seconds() > ventana:
                ini += 1
            tamanho = fin - ini + 1
            if mejor is None or tamanho > mejor[0]:
                mejor = (tamanho, ini, fin)
        if mejor and mejor[0] > umbral:
            tamanho, ini, fin = mejor
            rafagas.append({
                "ip": ip,
                "peticiones": tamanho,
                "ventana_s": (fechas[fin] - fechas[ini]).total_seconds(),
                "inicio": fechas[ini],
                "fin": fechas[fin],
            })
    return sorted(rafagas, key=lambda r: -r["peticiones"])


def analizar(lineas, umbral=UMBRAL, ventana=VENTANA_S):
    validas = []
    malformadas = 0
    for linea in lineas:
        parsed = parsear_linea(linea)
        if parsed is None:
            malformadas += 1
        else:
            validas.append(parsed)

    por_ip = defaultdict(list)
    for peticion in validas:
        por_ip[peticion["ip"]].append(peticion)

    return {
        "total": len(lineas),
        "validas": len(validas),
        "malformadas": malformadas,
        "por_estado": Counter(p["estado"] for p in validas),
        "top_ips": Counter({ip: len(p) for ip, p in por_ip.items()}).most_common(TOP_N),
        "top_rutas": Counter(p["ruta"] for p in validas).most_common(TOP_N),
        "rafagas": detectar_rafagas(por_ip, umbral, ventana),
        "umbral": umbral,
        "ventana_s": ventana,
    }


def _hora(dt):
    """HH:MM:SS.mmm, para los extremos de una ráfaga."""
    return f"{dt:%H:%M:%S}.{dt.microsecond // 1000:03d}"


def formatear(reporte):
    lineas = [
        "=== Analizador de logs ===",
        f"Líneas totales:      {reporte['total']}",
        f"Líneas válidas:      {reporte['validas']}",
        f"Líneas malformadas:  {reporte['malformadas']}",
        "",
        "Códigos de estado:",
    ]
    for estado, veces in sorted(reporte["por_estado"].items()):
        lineas.append(f"  {estado}  {veces}")

    lineas += ["", f"Top {TOP_N} IPs:"]
    for ip, veces in reporte["top_ips"]:
        lineas.append(f"  {ip:<16} {veces}")

    lineas += ["", f"Top {TOP_N} rutas:"]
    for ruta, veces in reporte["top_rutas"]:
        lineas.append(f"  {ruta:<24} {veces}")

    lineas += [
        "",
        f"Ráfagas (>{reporte['umbral']} peticiones "
        f"en {reporte['ventana_s']:g} s):",
    ]
    if not reporte["rafagas"]:
        lineas.append("  ninguna")
    for rafaga in reporte["rafagas"]:
        lineas.append(
            f"  {rafaga['ip']:<16} {rafaga['peticiones']} peticiones "
            f"en {rafaga['ventana_s']:.1f} s "
            f"[{_hora(rafaga['inicio'])} - {_hora(rafaga['fin'])}]"
        )
    return "\n".join(lineas)


def analizar_archivo(ruta, umbral=UMBRAL, ventana=VENTANA_S):
    with open(ruta, encoding="utf-8") as archivo:
        return analizar(archivo.read().splitlines(), umbral, ventana)


def main(argv):
    parser = argparse.ArgumentParser(
        description="Analiza un log Apache Common Log."
    )
    parser.add_argument("ruta", nargs="?", default="ejemplo.log")
    parser.add_argument("--umbral", type=int, default=UMBRAL,
                        help="peticiones por IP a superar en la ventana (def.: %(default)s)")
    parser.add_argument("--ventana", type=float, default=VENTANA_S,
                        help="tamaño de la ventana en segundos (def.: %(default)s)")
    args = parser.parse_args(argv[1:])
    if args.umbral < 1:
        parser.error("--umbral debe ser >= 1")
    if args.ventana <= 0:
        parser.error("--ventana debe ser > 0")
    print(formatear(analizar_archivo(args.ruta, args.umbral, args.ventana)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))