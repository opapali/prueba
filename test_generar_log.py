"""Tests del formato de línea del log generado (generar_log.py).

Ejecución:
    python -m unittest discover -v
"""
import random
import re
import unittest
from datetime import datetime, timedelta, timezone

from generar_log import ESTADOS, MALFORMADAS, _linea, _rafaga, generar_lineas

FECHA = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone(timedelta(hours=1)))

CODIGOS_ESPERADOS = {codigo for codigo, _ in ESTADOS}
PATRON = re.compile(
    r'^(?P<ip>\S+) - - \[(?P<fecha>[^\]]+)\] '
    r'"(?P<metodo>\S+) (?P<ruta>\S+) HTTP/[\d.]+" '
    r'(?P<estado>\d+) (?P<bytes>\d+)$'
)


PATRON_MS = re.compile(
    r' - - \[(?P<fecha>\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2}\.\d{3} [+-]\d{4})\] '
)


def estado_de(linea):
    """Código de estado entero de una línea de log; falla si no parsea."""
    match = PATRON.match(linea)
    assert match, f"línea no válida: {linea!r}"
    return int(match.group("estado"))


def fecha_de(linea):
    """Marca de tiempo entre corchetes; falla si no trae milisegundos."""
    match = PATRON_MS.search(linea)
    assert match, f"marca de tiempo no válida: {linea!r}"
    return match.group("fecha")


class TestEstadoEnLinea(unittest.TestCase):
    def test_estado_none_elige_un_codigo_de_estados(self):
        random.seed(7)
        codes = {estado_de(_linea(FECHA, "10.0.0.5")) for _ in range(300)}
        self.assertTrue(codes <= CODIGOS_ESPERADOS, f"codigos inesperados: {codes}")
        self.assertGreater(len(codes), 1, "estado=None siempre devuelve lo mismo")

    def test_estado_entero_se_respeta(self):
        self.assertEqual(
            estado_de(_linea(FECHA, "10.0.0.5", estado=404, bytes_=1)), 404
        )

    def test_tupla_se_desempaqueta(self):
        for tupla in [(200, 0), (500, 6), (301, 8)]:
            with self.subTest(tupla=tupla):
                linea = _linea(FECHA, "10.0.0.5", estado=tupla, bytes_=1)
                self.assertEqual(estado_de(linea), tupla[0])
                self.assertNotIn("(", linea)


class TestMarcasDeTiempo(unittest.TestCase):
    def test_toda_linea_generada_lleva_milisegundos(self):
        random.seed(3)
        # PATRON no valida la marca de tiempo, así que se filtran las muestras
        # malformadas por origen: estas líneas las construyó _linea().
        generadas = [l for l in generar_lineas(semilla=42) if l not in MALFORMADAS]
        self.assertGreater(len(generadas), 200)
        for linea in generadas:
            self.assertRegex(linea, PATRON_MS)

    def test_milisegundos_reflejan_el_datetime(self):
        dt = FECHA.replace(microsecond=7000)
        linea = _linea(dt, "10.0.0.5", bytes_=1)
        self.assertEqual(fecha_de(linea), "16/Dec/2026:12:00:00.007 +0100")

    def test_rafaga_conserva_el_intervalo_subsegundo(self):
        fechas = [fecha_de(l) for l in _rafaga(FECHA, "203.0.113.99", 5, 0.7)]
        self.assertEqual(fechas, [
            "16/Dec/2026:12:00:00.000 +0100",
            "16/Dec/2026:12:00:00.700 +0100",
            "16/Dec/2026:12:00:01.400 +0100",
            "16/Dec/2026:12:00:02.100 +0100",
            "16/Dec/2026:12:00:02.800 +0100",
        ])


class TestRafaga(unittest.TestCase):
    def setUp(self):
        self.lineas = list(_rafaga(FECHA, "203.0.113.99", 5, 0.7))

    def test_todas_las_lineas_son_validas(self):
        self.assertEqual(len(self.lineas), 5)
        for linea in self.lineas:
            estado_de(linea)

    def test_estado_siempre_200_entero(self):
        for linea in self.lineas:
            self.assertEqual(estado_de(linea), 200)
            self.assertNotIn("(200, 0)", linea)


class TestLogGenerado(unittest.TestCase):
    def setUp(self):
        random.seed(11)
        self.lineas = generar_lineas(semilla=42)

    def test_al_menos_200_lineas(self):
        self.assertGreaterEqual(len(self.lineas), 200)

    def test_ninguna_linea_valida_contiene_una_tupla(self):
        validas = [l for l in self.lineas if PATRON.match(l)]
        self.assertGreater(len(validas), 200)
        for linea in validas:
            self.assertRegex(linea, r' HTTP/[\d.]+" \d{3} \d+$')

    def test_rafagas_del_log_tienen_estado_200(self):
        por_ip = {}
        for linea in self.lineas:
            if linea.startswith("203.0.113.99 ") or linea.startswith("198.51.100.7 "):
                por_ip.setdefault(linea.split()[0], []).append(linea)
        self.assertEqual(len(por_ip["203.0.113.99"]), 45)
        self.assertEqual(len(por_ip["198.51.100.7"]), 30)
        for lineas in por_ip.values():
            for linea in lineas:
                self.assertEqual(estado_de(linea), 200)


if __name__ == "__main__":
    unittest.main()