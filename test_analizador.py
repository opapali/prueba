"""Tests del analizador de logs (analizador_logs.py).

Ejecución:
    python -m unittest discover -v
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from analizador_logs import (
    FORMATO_FECHA,
    UMBRAL,
    VENTANA_S,
    a_json,
    analizar,
    detectar_rafagas,
    formatear,
    main,
    parsear_linea,
)
from generar_log import MALFORMADAS, generar_lineas

TZ = timezone(timedelta(hours=1))
BASE = datetime(2026, 12, 16, 12, 0, 0, tzinfo=TZ)
VALIDA = '10.0.0.5 - - [16/Dec/2026:12:00:00 +0100] "GET /index.html HTTP/1.1" 200 512'


def linea(ip, segundos=0, ruta="/index.html", estado=200, bytes_=512):
    dt = BASE + timedelta(seconds=segundos)
    return (
        f"{ip} - - [{dt.strftime(FORMATO_FECHA)}] "
        f'"GET {ruta} HTTP/1.1" {estado} {bytes_}'
    )


class TestParseo(unittest.TestCase):
    def test_linea_valida(self):
        self.assertEqual(
            parsear_linea(VALIDA),
            {
                "ip": "10.0.0.5",
                "fecha": BASE,
                "metodo": "GET",
                "ruta": "/index.html",
                "estado": 200,
                "bytes": 512,
            },
        )

    def test_malformadas_del_generador(self):
        # La lista MALFORMADAS incluye una línea bien formada a propósito.
        resultados = [parsear_linea(l) for l in MALFORMADAS]
        invalidas = [l for l, r in zip(MALFORMADAS, resultados) if r is None]
        validas = [l for l, r in zip(MALFORMADAS, resultados) if r is not None]
        self.assertEqual(len(invalidas), len(MALFORMADAS) - 1)
        self.assertEqual(len(validas), 1)
        self.assertEqual(validas[0], MALFORMADAS[-1])

    def test_la_linea_valida_del_generador_se_parsea(self):
        # MALFORMADAS[-1] es la única bien formada de la lista: la forma de la
        # malformada de los bytes negativos con el valor en positivo.
        esperada = "192.168.1.10 - - [16/Dec/2026:11:00:08 +0000] " + '"GET /x HTTP/1.1" 200 512'
        self.assertEqual(MALFORMADAS[-1], esperada)
        self.assertEqual(
            parsear_linea(esperada),
            {
                "ip": "192.168.1.10",
                # La línea lleva +0000, no el +0100 del generador.
                "fecha": datetime(2026, 12, 16, 11, 0, 8, tzinfo=timezone.utc),
                "metodo": "GET",
                "ruta": "/x",
                "estado": 200,
                "bytes": 512,
            },
        )

    def test_acepta_milisegundos_en_la_fecha(self):
        con_ms = (
            '10.0.0.5 - - [16/Dec/2026:12:00:02.123 +0100] '
            '"GET /index.html HTTP/1.1" 200 512'
        )
        parseada = parsear_linea(con_ms)
        self.assertIsNotNone(parseada, "no acepta marcas con milisegundos")
        self.assertEqual(
            parseada["fecha"], BASE + timedelta(seconds=2, milliseconds=123)
        )

    def test_linea_vacia_es_malformada(self):
        self.assertIsNone(parsear_linea(""))

    def test_no_acepta_linea_con_campos_sobrantes(self):
        self.assertIsNone(parsear_linea(linea("10.0.0.5") + " 512"))

    def test_no_acepta_estado_de_dos_digitos(self):
        self.assertIsNone(parsear_linea(linea("10.0.0.5").rsplit(" ", 2)[0] + " 20 512"))


class TestAnalizar(unittest.TestCase):
    def test_vacio(self):
        reporte = analizar([])
        self.assertEqual(reporte["total"], 0)
        self.assertEqual(reporte["validas"], 0)
        self.assertEqual(reporte["malformadas"], 0)
        self.assertEqual(reporte["rafagas"], [])

    def test_contadores_y_rankings(self):
        lineas = [
            linea("10.0.0.5", 0, estado=200),
            linea("10.0.0.5", 1, estado=404),
            linea("10.0.0.6", 2, estado=200),
            "basura",
        ]
        reporte = analizar(lineas)
        self.assertEqual(reporte["total"], 4)
        self.assertEqual(reporte["validas"], 3)
        self.assertEqual(reporte["malformadas"], 1)
        self.assertEqual(dict(reporte["por_estado"]), {200: 2, 404: 1})
        self.assertEqual(reporte["top_ips"][0], ("10.0.0.5", 2))
        self.assertEqual(reporte["top_rutas"][0], ("/index.html", 3))

    def test_contadores_del_log_de_ejemplo(self):
        # 220 de tráfico + 45 + 30 de ráfagas + la única línea buena de MALFORMADAS.
        reporte = analizar(generar_lineas(semilla=42))
        self.assertEqual(reporte["total"], 307)
        self.assertEqual(reporte["validas"], 296)
        self.assertEqual(reporte["malformadas"], 11)

    def test_log_de_ejemplo_detecta_solo_la_rafaga_grande(self):
        reporte = analizar(generar_lineas(semilla=42))
        ips = [r["ip"] for r in reporte["rafagas"]]
        self.assertEqual(ips, ["203.0.113.99"])
        self.assertEqual(reporte["rafagas"][0]["peticiones"], 45)


class TestRafagas(unittest.TestCase):
    def rafaga_de(self, ip, n, paso_s):
        por_ip = {ip: [{"fecha": BASE + timedelta(seconds=i * paso_s)} for i in range(n)]}
        return detectar_rafagas(por_ip)

    def test_umbral_estricto(self):
        self.assertEqual(self.rafaga_de("10.0.0.5", UMBRAL, 2), [])
        detectadas = self.rafaga_de("10.0.0.5", UMBRAL + 1, 2)
        self.assertEqual(len(detectadas), 1)
        self.assertEqual(detectadas[0]["peticiones"], UMBRAL + 1)

    def test_ventana_deslizante_no_suma_toda_la_ip(self):
        # 60 peticiones cada 5 s: cada ventana de 60 s contiene 13, no 60.
        detectadas = self.rafaga_de("10.0.0.5", 60, 5)
        self.assertEqual(detectadas, [])

    def test_ventana_inclusiva_en_el_limite(self):
        detectadas = self.rafaga_de("10.0.0.5", UMBRAL + 1, VENTANA_S / UMBRAL)
        self.assertEqual(detectadas[0]["ventana_s"], VENTANA_S)

    def test_umbral_y_ventana_parametrizables(self):
        # 45 peticiones cada 0,7 s: todas caen en una ventana de 60 s.
        con_ventana_60 = self.rafaga_de("10.0.0.5", 45, 0.7)
        self.assertEqual(con_ventana_60[0]["peticiones"], 45)

        # Subiendo el umbral por encima de 45 ya no hay ráfaga.
        por_ip = {
            "10.0.0.5": [
                {"fecha": BASE + timedelta(seconds=i * 0.7)} for i in range(45)
            ]
        }
        self.assertEqual(detectar_rafagas(por_ip, umbral=45), [])
        self.assertEqual(len(detectar_rafagas(por_ip, umbral=44)), 1)

        # Acortando la ventana a 10 s se recorta el pico a 15 peticiones.
        # El umbral sigue aplicándose, así que se baja junto con la ventana.
        cortada = detectar_rafagas(por_ip, umbral=10, ventana=10)
        self.assertEqual(cortada[0]["peticiones"], 15)
        self.assertEqual(cortada[0]["ventana_s"], 9.8)

        # Con la ventana corta y el umbral original no hay nada que reportar.
        self.assertEqual(detectar_rafagas(por_ip, ventana=10), [])

    def test_la_ventana_usa_los_subsegundos(self):
        # 203.0.113.99 emite 45 peticiones cada 0,7 s: en una ventana de 7,5 s
        # caben 11 (12 abarcarían 7,7 s). Si las marcas se truncaran al segundo
        # la ventana contendría 12 y saltaría el umbral.
        reporte = analizar(generar_lineas(semilla=42), umbral=11, ventana=7.5)
        self.assertEqual(reporte["rafagas"], [])

    def test_analizar_propaga_umbral_y_ventana_al_informe(self):
        reporte = analizar(generar_lineas(semilla=42), umbral=44, ventana=45)
        self.assertEqual(reporte["umbral"], 44)
        self.assertEqual(reporte["ventana_s"], 45)
        self.assertEqual([r["ip"] for r in reporte["rafagas"]], ["203.0.113.99"])
        self.assertIn("Ráfagas (>44 peticiones en 45 s):", formatear(reporte))

    def test_varias_ips_se_ordenan_por_volumen(self):
        por_ip = {
            "10.0.0.1": [{"fecha": BASE + timedelta(seconds=i)} for i in range(35)],
            "10.0.0.2": [{"fecha": BASE + timedelta(seconds=i)} for i in range(40)],
        }
        rafagas = detectar_rafagas(por_ip)
        self.assertEqual([r["ip"] for r in rafagas], ["10.0.0.2", "10.0.0.1"])


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = os.path.join(self.tmp.name, "log.log")
        contenido = "\n".join(generar_lineas(semilla=42)) + "\n"
        for nombre in ("log.log", "ejemplo.log"):
            with open(os.path.join(self.tmp.name, nombre), "w", encoding="utf-8") as f:
                f.write(contenido)

    def tearDown(self):
        self.tmp.cleanup()

    def ejecutar(self, argv, cwd=None):
        salida, errores = io.StringIO(), io.StringIO()
        anterior = os.getcwd()
        if cwd:
            os.chdir(cwd)
        try:
            with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
                codigo = main(argv)
        finally:
            if cwd:
                os.chdir(anterior)
        return codigo, salida.getvalue(), errores.getvalue()

    def test_ruta_posicional_y_rafaga(self):
        codigo, texto, _ = self.ejecutar(["analizador_logs.py", self.ruta])
        self.assertEqual(codigo, 0)
        self.assertIn("Ráfagas (>30 peticiones en 60 s):", texto)
        # 45 peticiones cada 0,7 s -> 44 intervalos = 30,8 s de span.
        self.assertIn("203.0.113.99     45 peticiones en 30.8 s", texto)

    def test_ruta_por_defecto_ejemplo_log(self):
        codigo, texto, _ = self.ejecutar(["analizador_logs.py"], cwd=self.tmp.name)
        self.assertEqual(codigo, 0)
        self.assertIn("203.0.113.99", texto)

    def test_umbral_y_ventana_por_opciones(self):
        _, texto, _ = self.ejecutar(
            ["analizador_logs.py", self.ruta, "--umbral", "50", "--ventana", "30"]
        )
        self.assertIn("Ráfagas (>50 peticiones en 30 s):", texto)
        self.assertIn("  ninguna", texto)

    def test_ventana_decimal(self):
        _, texto, _ = self.ejecutar(
            ["analizador_logs.py", self.ruta, "--ventana", "7.5"]
        )
        self.assertIn("Ráfagas (>30 peticiones en 7.5 s):", texto)

    def test_salida_json_por_opcion(self):
        codigo, texto, _ = self.ejecutar(["analizador_logs.py", self.ruta, "--json"])
        self.assertEqual(codigo, 0)
        # stdout lleva solo el JSON: si hubiera texto del informe, esto petaría.
        datos = json.loads(texto)
        self.assertEqual(datos["archivo"], self.ruta)
        self.assertNotIn("=== Analizador", texto)

    def test_ayuda(self):
        with self.assertRaises(SystemExit):
            self.ejecutar(["analizador_logs.py", "--help"])

    def test_valores_invalidos(self):
        for argv in (["--umbral", "0"], ["--ventana", "0"], ["--ventana", "-5"]):
            with self.subTest(argv=argv):
                with self.assertRaises(SystemExit):
                    self.ejecutar(["analizador_logs.py", self.ruta] + argv)


class TestInforme(unittest.TestCase):
    def test_informe_menciona_rafaga_y_malformadas(self):
        informe = formatear(analizar(generar_lineas(semilla=42)))
        self.assertIn("203.0.113.99", informe)
        self.assertIn("Líneas malformadas:  11", informe)
        self.assertIn("198.51.100.7", informe)  # top IPs, pero no como ráfaga

    def test_los_extremos_de_rafaga_llevan_milisegundos(self):
        informe = formatear(analizar(generar_lineas(semilla=42)))
        # La ráfaga grande va de la primera a la última petición: 44 intervalos
        # de 0,7 s desde las 12:00:00.000.
        self.assertIn("[12:00:00.000 - 12:00:30.800]", informe)


class TestJson(unittest.TestCase):
    def setUp(self):
        self.datos = json.loads(a_json(analizar(generar_lineas(semilla=42)), "ejemplo.log"))

    def test_lleva_las_ocho_claves_del_informe(self):
        self.assertEqual(
            sorted(self.datos),
            ["archivo", "codigos_estado", "lineas", "rafagas", "top_ips",
             "top_rutas", "umbral", "ventana_s"],
        )
        self.assertEqual(self.datos["archivo"], "ejemplo.log")
        self.assertEqual(self.datos["lineas"]["totales"], 307)

    def test_los_codigos_de_estado_tienen_clave_de_texto(self):
        # JSON no admite claves numéricas: 200 acaba siendo "200".
        self.assertEqual(self.datos["codigos_estado"]["200"], 124)

    def test_los_extremos_de_rafaga_son_iso_con_milisegundos(self):
        # Los dos extremos llevan .mmm, también cuando la fracción es 0:
        # sin timespec, jq se encontraría dos formatos de hora distintos.
        rafaga = self.datos["rafagas"][0]
        self.assertEqual(rafaga["ip"], "203.0.113.99")
        self.assertEqual(rafaga["peticiones"], 45)
        self.assertEqual(rafaga["inicio"], "2026-12-16T12:00:00.000+01:00")
        self.assertEqual(rafaga["fin"], "2026-12-16T12:00:30.800+01:00")


if __name__ == "__main__":
    unittest.main()