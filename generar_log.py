"""Genera un log de ejemplo en formato Apache Common Log (200+ líneas).

Uso:
    python generar_log.py [destino]     # por defecto: ejemplo.log
"""
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

IPS = [
    "192.168.1.10", "192.168.1.23", "10.0.0.5", "10.0.0.42",
    "172.16.4.9", "172.16.4.77", "83.56.12.3", "83.56.12.90",
]
RUTAS = [
    "/index.html", "/about.html", "/contact.html", "/api/data",
    "/images/logo.png", "/css/estilo.css", "/producto/1", "/producto/2",
]
ESTADOS = [(200, 70), (301, 8), (304, 6), (404, 10), (500, 6)]
METODOS = ["GET", "GET", "GET", "GET", "POST", "HEAD"]

MALFORMADAS = [
    "esto-no-es-un-log",
    '192.168.1.10 - - [16/Dec/2026:11:00:00 +0000] GET /index.html HTTP/1.1" 200 512',
    '192.168.1.10 - - [16/Dec/2026:11:00:01 +0000] "GET /index.html HTTP/1.1" 20',
    '192.168.1.10 - - [fecha-rara] "GET /index.html HTTP/1.1" 200 512',
    '192.168.1.10 - - [16/Dec/2026:11:00:02 +0000] "GET /index.html" 200 512',
    "",
    '192.168.1.10 - - [16/Dec/2026:11:00:03 +0000] "GET /index.html HTTP/1.1" abc 512',
    '192.168.1.10 - - [16/Dec/2026:11:00:04 +0000] "GET /x HTTP/1.1" 200 512 512',
    '192.168.1.10 - - 16/Dec/2026:11:00:05 +0000] "GET /x HTTP/1.1" 200 512',
    '192.168.1.10 - - [16/Dec/2026:11:00:06 +0000] "GET /x HTTP/1.1" 200 -512',
    "linea-truncada '192.168.1.10 - - [16/Dec/2026:11:00:07 +0000]",
    '192.168.1.10 - - [16/Dec/2026:11:00:08 +0000] "GET /x HTTP/1.1" 200 512',
]

TZ = timezone(timedelta(hours=1))


def _linea(dt, ip, ruta=None, metodo=None, estado=None, bytes_=None):
    if estado is None:
        estado, _ = random.choice(ESTADOS)
    elif isinstance(estado, tuple):
        estado = estado[0]
    if bytes_ is None:
        bytes_ = random.randint(200, 50000)
    hora = dt.strftime("%d/%b/%Y:%H:%M:%S")
    marca = f"{hora}.{dt.microsecond // 1000:03d} {dt.strftime('%z')}"
    return (
        f"{ip} - - [{marca}] "
        f'"{metodo or random.choice(METODOS)} {ruta or random.choice(RUTAS)} '
        f'HTTP/1.1" {estado} {bytes_}'
    )


def _rafaga(inicio, ip, n, intervalo_s):
    """n peticiones de una IP separadas por intervalo_s segundos."""
    dt = inicio
    for _ in range(n):
        yield _linea(dt, ip, ruta="/api/data", metodo="GET", estado=200, bytes_=312)
        dt += timedelta(seconds=intervalo_s)


def generar_lineas(semilla=42):
    """Devuelve la lista de líneas del log de ejemplo (>= 200)."""
    rng = random.Random(semilla)
    random.seed(semilla)
    lineas = []
    base = datetime(2026, 12, 16, 9, 0, 0, tzinfo=TZ)

    # Tráfico normal repartido entre las 09:00 y las 15:59 del día 16.
    for _ in range(220):
        dt = base + timedelta(minutes=rng.randint(0, 6 * 60), seconds=rng.randint(0, 59))
        lineas.append(_linea(dt, rng.choice(IPS)))

    # Ráfaga 1: 45 peticiones en 30 s  -> supera el umbral (>30 en 60 s).
    raf1 = datetime(2026, 12, 16, 12, 0, 0, tzinfo=TZ)
    lineas.extend(_rafaga(raf1, "203.0.113.99", 45, 0.7))

    # Ráfaga 2: 30 peticiones en 50 s -> exactamente 30, NO debe contarse.
    raf2 = datetime(2026, 12, 16, 13, 30, 0, tzinfo=TZ)
    lineas.extend(_rafaga(raf2, "198.51.100.7", 30, 1.7))

    # Líneas malformadas intercaladas.
    for mal in MALFORMADAS:
        pos = rng.randint(0, len(lineas))
        lineas.insert(pos, mal)

    rng.shuffle(lineas)
    return lineas


def generar_log(destino="ejemplo.log", semilla=42):
    lineas = generar_lineas(semilla)
    Path(destino).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return len(lineas)


if __name__ == "__main__":
    destino = sys.argv[1] if len(sys.argv) > 1 else "ejemplo.log"
    n = generar_log(destino)
    print(f"Log de ejemplo generado en {destino} ({n} líneas)")