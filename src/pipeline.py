"""Pipeline diario del clima de Posadas.

Extrae datos diarios del archivo histórico de Open-Meteo, los transforma a
filas, los carga en Postgres (Supabase) y exporta un CSV con toda la tabla.

Uso:
    python src/pipeline.py                      # últimos 10 días (corrida diaria)
    python src/pipeline.py --desde 2015-01-01   # carga inicial del histórico

Necesita la variable de entorno DATABASE_URL (cadena de conexión de Postgres).
"""
import argparse
import csv
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests

# Posadas, Misiones
LATITUD = -27.37
LONGITUD = -55.90
ZONA_HORARIA = "America/Argentina/Cordoba"
URL_ARCHIVO = "https://archive-api.open-meteo.com/v1/archive"

# Variable de la API -> columna de nuestra tabla
VARIABLES = {
    "weather_code": "codigo_clima",
    "temperature_2m_max": "temp_max_c",
    "temperature_2m_min": "temp_min_c",
    "temperature_2m_mean": "temp_media_c",
    "apparent_temperature_max": "sensacion_max_c",
    "precipitation_sum": "lluvia_mm",
    "precipitation_hours": "horas_lluvia",
    "wind_speed_10m_max": "viento_max_kmh",
    "relative_humidity_2m_mean": "humedad_media_pct",
    "sunshine_duration": "horas_sol",
}
TABLA = "clima.clima_diario"
COLUMNAS = ["fecha"] + list(VARIABLES.values())
RUTA_CSV = Path(__file__).resolve().parent.parent / "data" / "clima_posadas.csv"


# ---------- 1. Extraer ----------
def tramos(desde: date, hasta: date, dias: int = 366):
    """Parte un rango largo en tramos de hasta un año, para no pedir todo de una vez."""
    inicio = desde
    while inicio <= hasta:
        fin = min(inicio + timedelta(days=dias - 1), hasta)
        yield inicio, fin
        inicio = fin + timedelta(days=1)


def extraer(desde: date, hasta: date, intentos: int = 3) -> dict:
    """Pide a Open-Meteo los datos diarios entre dos fechas (inclusive).

    Si la API tarda o falla, reintenta hasta 3 veces esperando un poco más cada vez.
    """
    parametros = {
        "latitude": LATITUD,
        "longitude": LONGITUD,
        "start_date": desde.isoformat(),
        "end_date": hasta.isoformat(),
        "daily": ",".join(VARIABLES),
        "timezone": ZONA_HORARIA,
    }
    for intento in range(1, intentos + 1):
        try:
            respuesta = requests.get(URL_ARCHIVO, params=parametros, timeout=120)
            respuesta.raise_for_status()
            break
        except requests.RequestException as error:
            if intento == intentos:
                raise
            espera = 10 * intento
            print(f"  Intento {intento} falló ({error.__class__.__name__}); reintento en {espera} s")
            time.sleep(espera)
    datos = respuesta.json()
    if datos.get("error"):
        raise RuntimeError(f"Open-Meteo devolvió un error: {datos.get('reason')}")
    return datos


# ---------- 2. Transformar ----------
def transformar(datos: dict) -> list[dict]:
    """Convierte las listas paralelas de la API en una fila por día.

    Descarta los días que todavía no tienen temperatura (la API puede
    devolver null para los días más recientes).
    """
    diario = datos["daily"]
    filas = []
    for i, fecha in enumerate(diario["time"]):
        fila = {"fecha": fecha}
        for variable, columna in VARIABLES.items():
            fila[columna] = diario[variable][i]
        if fila["horas_sol"] is not None:
            fila["horas_sol"] = round(fila["horas_sol"] / 3600, 1)  # segundos -> horas
        if fila["temp_max_c"] is None:
            continue
        filas.append(fila)
    return filas


# ---------- 3. Cargar ----------
def cargar(filas: list[dict], conexion) -> None:
    """Inserta o actualiza (upsert) cada día en la tabla clima.clima_diario."""
    columnas_sql = ", ".join(COLUMNAS)
    marcadores = ", ".join(f"%({c})s" for c in COLUMNAS)
    actualizar = ", ".join(f"{c} = excluded.{c}" for c in COLUMNAS if c != "fecha")
    consulta = (
        f"insert into {TABLA} ({columnas_sql}) values ({marcadores}) "
        f"on conflict (fecha) do update set {actualizar}, actualizado_en = now()"
    )
    with conexion.cursor() as cur:
        cur.executemany(consulta, filas)
    conexion.commit()


def exportar_csv(conexion, ruta: Path = RUTA_CSV) -> int:
    """Escribe toda la tabla en un CSV (fuente alternativa para los tableros)."""
    with conexion.cursor() as cur:
        cur.execute(f"select {', '.join(COLUMNAS)} from {TABLA} order by fecha")
        filas = cur.fetchall()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        escritor.writerow(COLUMNAS)
        escritor.writerows(filas)
    return len(filas)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline del clima de Posadas")
    parser.add_argument("--desde", type=date.fromisoformat,
                        help="Fecha inicial (AAAA-MM-DD). Por defecto, hace 10 días.")
    args = parser.parse_args()

    hasta = date.today() - timedelta(days=1)          # ayer: el último día completo
    desde = args.desde or hasta - timedelta(days=9)   # 10 días: cubre correcciones y corridas perdidas

    url_base = os.environ.get("DATABASE_URL")
    if not url_base:
        sys.exit("Falta la variable de entorno DATABASE_URL")

    import psycopg  # se importa acá para poder probar extraer/transformar sin la base

    with psycopg.connect(url_base) as conexion:
        for inicio, fin in tramos(desde, hasta):
            print(f"Extrayendo de {inicio} a {fin}...")
            filas = transformar(extraer(inicio, fin))
            cargar(filas, conexion)
            print(f"  {len(filas)} días cargados")
        total = exportar_csv(conexion)
    print(f"Carga lista. La tabla tiene {total} días.")


if __name__ == "__main__":
    main()
