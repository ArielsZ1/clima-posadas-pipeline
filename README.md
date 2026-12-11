# Clima de Posadas: pipeline de datos diario

Pipeline ETL que todos los días baja el clima del día anterior en Posadas (Misiones, Argentina),
lo guarda en PostgreSQL y lo deja listo para tableros en Power BI o Looker Studio.

## Cómo funciona

```
GitHub Actions (todos los días, 9:00 AR)
        │
        ▼
src/pipeline.py ── extraer ──► API de archivo histórico de Open-Meteo
        │          transformar (una fila por día)
        │          cargar (upsert)
        ▼
PostgreSQL en Supabase ── esquema clima: tabla clima_diario + vista v_clima_mensual
        │
        ├──► Power BI / Looker Studio (conector PostgreSQL)
        └──► data/clima_posadas.csv (copia en el repo)
```

- **Extraer:** pide temperatura, sensación térmica, lluvia, viento, humedad y horas de sol.
- **Transformar:** convierte la respuesta en una fila por día y pasa las horas de sol de segundos a horas.
- **Cargar:** cada corrida vuelve a escribir los últimos 10 días. Así corrige los días recientes,
  que Open-Meteo ajusta cuando le llegan datos de reanálisis, y recupera cualquier día perdido.
  La clave primaria es la fecha, así que nunca hay filas duplicadas.

## Puesta en marcha

1. Correr `sql/01_schema.sql` en la base. Crea el esquema `clima` y un usuario
   `clima_pipeline` que solo puede tocar ese esquema.
2. Darle contraseña a ese usuario: `alter role clima_pipeline with login password '...';`
3. Guardar la cadena de conexión de ese usuario como secreto `DATABASE_URL` en GitHub.
4. Carga inicial del histórico: en GitHub, Actions → "Clima diario de Posadas" →
   Run workflow, con `desde` = `2015-01-01`.
5. Desde ahí, la corrida diaria la hace `.github/workflows/diario.yml` sola.

## Pruebas

```
pip install -r requirements.txt pytest
pytest
```

## Datos

Datos meteorológicos de [Open-Meteo](https://open-meteo.com/), bajo licencia CC BY 4.0.
Son datos de modelos y reanálisis para la ubicación de Posadas, no de una estación puntual.
