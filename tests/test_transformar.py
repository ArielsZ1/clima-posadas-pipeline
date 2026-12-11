import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from pipeline import transformar  # noqa: E402

# Respuesta real de Open-Meteo para Posadas, 8 al 10 de diciembre de 2026
MUESTRA = {"daily": {
    "time": ["2026-12-08", "2026-12-09", "2026-12-10"],
    "weather_code": [53, 55, 61],
    "temperature_2m_max": [32.5, 29.2, 28.3],
    "temperature_2m_min": [22.2, 23.6, 23.4],
    "temperature_2m_mean": [27.0, 25.3, 25.6],
    "apparent_temperature_max": [36.5, 32.0, 32.4],
    "precipitation_sum": [0.90, 2.50, 4.50],
    "precipitation_hours": [4.0, 7.0, 14.0],
    "wind_speed_10m_max": [16.3, 18.7, 12.7],
    "relative_humidity_2m_mean": [73, 85, 84],
    "sunshine_duration": [41176.15, 38795.62, 39844.24],
}}


def test_una_fila_por_dia():
    filas = transformar(MUESTRA)
    assert [f["fecha"] for f in filas] == ["2026-12-08", "2026-12-09", "2026-12-10"]
    assert filas[0]["temp_max_c"] == 32.5
    assert filas[2]["lluvia_mm"] == 4.50


def test_sol_en_horas():
    assert transformar(MUESTRA)[0]["horas_sol"] == 11.4


def test_descarta_dias_sin_dato():
    import copy
    m = copy.deepcopy(MUESTRA)
    m["daily"]["temperature_2m_max"][2] = None
    assert len(transformar(m)) == 2
