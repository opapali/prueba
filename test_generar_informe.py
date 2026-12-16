"""Tests del generador de la página HTML (generar_informe.py).

Ejecución:
    python -m unittest discover -v
"""
import contextlib
import html
import io
import os
import tempfile
import unittest

from analizador_logs import analizar_archivo, a_json, formatear
from generar_informe import construir_html, main
from generar_log import generar_lineas


class TestPagina(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "ejemplo.log")
        with open(self.log, "w", encoding="utf-8") as f:
            f.write("\n".join(generar_lineas(semilla=42)) + "\n")
        self.pagina = construir_html(self.log)

    def tearDown(self):
        self.tmp.cleanup()

    def test_un_li_por_linea_del_log(self):
        self.assertEqual(self.pagina.count("<li"), 307)

    def test_marca_las_malformadas_y_las_de_la_rafaga(self):
        # Los chips de la leyenda usan class="chip mal", no class="mal".
        self.assertEqual(self.pagina.count('class="mal"'), 11)
        self.assertEqual(self.pagina.count('class="raf"'), 45)

    def test_lleva_el_mismo_informe_que_la_cli(self):
        reporte = analizar_archivo(self.log)
        self.assertIn(html.escape(formatear(reporte)), self.pagina)
        self.assertIn(html.escape(a_json(reporte, self.log)), self.pagina)

    def test_un_log_sin_rafagas_no_rompe_la_pagina(self):
        ruta = os.path.join(self.tmp.name, "pequeno.log")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write('10.0.0.5 - - [16/Dec/2026:12:00:00 +0100] '
                    '"GET /x HTTP/1.1" 200 512\n')
        pagina = construir_html(ruta)
        self.assertIn("ninguna IP por encima del umbral", pagina)
        self.assertIn("pequeno.log", pagina)  # el nombre sale del fichero

    def test_main_escribe_el_destino(self):
        destino = os.path.join(self.tmp.name, "pagina.html")
        with contextlib.redirect_stdout(io.StringIO()):  # el print de main no ensucia
            codigo = main(["generar_informe.py", self.log, destino])
        self.assertEqual(codigo, 0)
        with open(destino, encoding="utf-8") as f:
            self.assertEqual(f.read(), self.pagina)


if __name__ == "__main__":
    unittest.main()