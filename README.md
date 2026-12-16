# Analizador de logs

Utilidades Python (stdlib only, sin dependencias) para generar un log de ejemplo en
formato Apache Common Log y analizarlo.

```
generar_log.py      generador del log de ejemplo
analizador_logs.py  analizador: estadísticas y detección de ráfagas
generar_informe.py  página HTML con el log y el informe
test_generar_log.py tests del generador
test_analizador.py  tests del analizador
test_generar_informe.py tests de la página
ejemplo.log         log de ejemplo generado con generar_log.py (no se versiona)
```

Requisitos: Python 3.13 (probado; 3.11 o superior debería funcionar). No hay que instalar nada.

## Generar el log de ejemplo

```
python generar_log.py [destino]
```

`destino` por defecto es `ejemplo.log`. Con semilla 42 genera 307 líneas: 220
peticiones de tráfico normal entre las 09:00 y las 15:59, dos ráfagas y 12 líneas
intercaladas (11 malformadas y 1 bien formada a propósito). Las marcas de tiempo
llevan milisegundos (`.mmm`), así que los intervalos subsegundo de las ráfagas se
conservan en el fichero.

```
python generar_log.py ejemplo.log
Log de ejemplo generado en ejemplo.log (307 líneas)
```

## Analizar un log

```
python analizador_logs.py [ruta] [--umbral N] [--ventana SEGUNDOS] [--json]
```

```
usage: analizador_logs.py [-h] [--umbral UMBRAL] [--ventana VENTANA] [--json] [ruta]

Analiza un log Apache Common Log.

positional arguments:
  ruta

options:
  -h, --help         show this help message and exit
  --umbral UMBRAL    peticiones por IP a superar en la ventana (def.: 30)
  --ventana VENTANA  tamaño de la ventana en segundos (def.: 60)
  --json             imprime el informe en JSON en vez de texto
```

| Argumento | Por defecto | Descripción |
|---|---|---|
| `ruta` | `ejemplo.log` | Archivo de log a analizar (posicional). |
| `--umbral` | `30` | Peticiones por IP que hay que **superar** en la ventana. Debe ser ≥ 1. |
| `--ventana` | `60` | Tamaño de la ventana deslizante, en segundos. Acepta decimales. Debe ser > 0. |
| `--json` | apagado | Emite el informe como JSON en stdout, en vez del texto. |

Ambas opciones se aplican **por IP**: se toman las marcas de tiempo de cada IP
ordenadas y se recorre con una ventana deslizante de dos punteros. Una IP se
reporta como ráfaga si en alguna ventana de `--ventana` segundos acumula **más de**
`--umbral` peticiones (umbral estricto: 30 peticiones exactas no cuentan).

Valores inválidos terminan con código de salida 2:

```
python analizador_logs.py ejemplo.log --umbral 0
usage: analizador_logs.py [-h] [--umbral UMBRAL] [--ventana VENTANA] [ruta]
analizador_logs.py: error: --umbral debe ser >= 1
```

### Ejemplos

Configuración por defecto (`>30` en `60 s`): solo la ráfaga grande.

```
python analizador_logs.py ejemplo.log
[...]
Ráfagas (>30 peticiones en 60 s):
  203.0.113.99     45 peticiones en 30.8 s [12:00:00.000 - 12:00:30.800]
```

Bajando el umbral a 25, la segunda ráfaga (30 peticiones cada 1.7 s) también entra:

```
python analizador_logs.py ejemplo.log --umbral 25 --ventana 45
[...]
Ráfagas (>25 peticiones en 45 s):
  203.0.113.99     45 peticiones en 30.8 s [12:00:00.000 - 12:00:30.800]
  198.51.100.7     27 peticiones en 44.2 s [13:30:00.000 - 13:30:44.200]
```

Acortando la ventana a 7.5 s el pico por ventana cae por debajo del umbral:

```
python analizador_logs.py ejemplo.log --ventana 7.5
[...]
Ráfagas (>30 peticiones en 7.5 s):
  ninguna
```

El encabezado de la sección de ráfagas refleja siempre los valores en uso, no los
por defecto.

### Informe completo

```
=== Analizador de logs ===
Líneas totales:      307
Líneas válidas:      296
Líneas malformadas:  11

Códigos de estado:
  200  124
  301  38
  304  40
  404  42
  500  52

Top 5 IPs:
  203.0.113.99     45
  10.0.0.42        34
  192.168.1.23     31
  192.168.1.10     31
  198.51.100.7     30

Top 5 rutas:
  /api/data                116
  /images/logo.png         33
  /about.html              33
  /producto/1              29
  /css/estilo.css          25

Ráfagas (>30 peticiones en 60 s):
  203.0.113.99     45 peticiones en 30.8 s [12:00:00.000 - 12:00:30.800]
```

Una línea es válida si coincide con el patrón Common Log y su marca de tiempo se
parsea con `%d/%b/%Y:%H:%M:%S %z` o con `%d/%b/%Y:%H:%M:%S.%f %z` (milisegundos
opcionales; se aceptan las dos formas):

```
203.0.113.99 - - [16/Dec/2026:12:00:01.400 +0100] "GET /api/data HTTP/1.1" 200 312
```

La ventana de ráfagas y los extremos que imprime el informe trabajan con la
resolución completa del `datetime`: los extremos se muestran como `HH:MM:SS.mmm`.

### Salida en JSON

`--json` emite los mismos datos que el informe de texto, serializados y con stdout
limpio, para poder encadenarlos con `jq` u otro lector:

```
python analizador_logs.py ejemplo.log --json
{
  "archivo": "ejemplo.log",
  "umbral": 30,
  "ventana_s": 60,
  "lineas": {
    "totales": 307,
    "validas": 296,
    "malformadas": 11
  },
  "codigos_estado": {
    "200": 124,
    "301": 38,
    "304": 40,
    "404": 42,
    "500": 52
  },
  "top_ips": [
    {"ip": "203.0.113.99", "peticiones": 45},
    {"ip": "10.0.0.42", "peticiones": 34}
  ],
  "top_rutas": [
    {"ruta": "/api/data", "peticiones": 116}
  ],
  "rafagas": [
    {
      "ip": "203.0.113.99",
      "peticiones": 45,
      "ventana_s": 30.8,
      "inicio": "2026-12-16T12:00:00.000+01:00",
      "fin": "2026-12-16T12:00:30.800+01:00"
    }
  ]
}
```

`top_ips` y `top_rutas` salen truncados a 5 elementos en el JSON igual que en el
texto, pero como objetos. Las claves de `codigos_estado` son texto porque JSON no
admite claves numéricas (`200` acaba siendo `"200"`). Las horas de `inicio` y `fin`
son ISO 8601 con offset y **siempre** con milisegundos, también cuando la fracción es
cero, para que un mismo lector no reciba dos formatos de hora distintos.

El uso pensado es el encadenado:

```
python analizador_logs.py ejemplo.log --json --umbral 25 --ventana 45 | jq -r '.rafagas[] | .ip'
203.0.113.99
198.51.100.7
```

En `cmd.exe` el filtro va entre comillas dobles (`jq -r ".rafagas[] | .ip"`): el shell
solo protege el `|` entre dobles y con comillas simples lo parte él. En PowerShell
valen las comillas simples tal cual.

`--json` y el informe de texto son excluyentes: un formato por ejecución.

## Página HTML

`generar_informe.py` monta una página de dos paneles: el log línea a línea (las
malformadas y las que caen dentro de la ventana de una ráfaga van marcadas con
color) y, al lado, el informe de texto con el JSON en un desplegable. No duplica
lógica: llama a `formatear()` y a `a_json()` del analizador, así que la página y la
terminal muestran exactamente lo mismo.

```
python generar_informe.py [log] [destino]
```

| Argumento | Por defecto | Descripción |
|---|---|---|
| `log` | `ejemplo.log` | Fichero de log que se pinta en el panel izquierdo. |
| `destino` | `informe.html` | Página escrita en disco. |

```
python generar_informe.py
informe.html escrito (59362 caracteres)
```

La salida es un fragmento autocontenido (CSS embebido, sin webfonts ni scripts) que
se sirve desde cualquier sitio. Ningún dato del texto está hardcodeado: el resumen
de la cabecera y el párrafo final se derivan del reporte, así que con otro log
cambia lo que cambia el informe.

## Tests

Los tests usan `unittest` de la librería estándar (pytest no está instalado):

```
python -m unittest discover -v
```

46 tests: parseo del Common Log (con y sin milisegundos, y la única línea bien
formada de `MALFORMADAS` comprobada campo a campo), marcas de tiempo del
generador, conteos y rankings (307 totales, 296 válidas y 11 malformadas en el log
de ejemplo), detección de ráfagas con ventana deslizante y umbral
estricto, precisión subsegundo en la ventana, umbral y ventana parametrizables, CLI
(`--help`, ruta por defecto, opciones, valores inválidos, `--json`), el informe de
texto y la serialización del informe a JSON, y la página HTML (un `<li>` por línea,
marcado de malformadas y ráfaga, mismo informe que la CLI, log sin ráfagas y
escritura del destino).

## Repositorio

Remoto `origin`: <https://github.com/opapali/prueba>

```
git clone https://github.com/opapali/prueba
cd prueba
python generar_log.py ejemplo.log
python analizador_logs.py ejemplo.log
```

La rama de trabajo es `main`, que sigue a `origin/main`.
