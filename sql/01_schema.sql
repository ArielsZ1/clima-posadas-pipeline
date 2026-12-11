-- Todo el proyecto vive en su propio esquema, "clima", para no mezclarse
-- con otras tablas de la misma base.
create schema if not exists clima;

-- Tabla principal: una fila por día (hora de Argentina).
-- La clave primaria es la fecha: si el pipeline vuelve a cargar un día,
-- actualiza esa fila en vez de duplicarla.
create table if not exists clima.clima_diario (
    fecha                  date primary key,
    codigo_clima           smallint,       -- código WMO (0 despejado, 61 lluvia, etc.)
    temp_max_c             numeric(4,1),
    temp_min_c             numeric(4,1),
    temp_media_c           numeric(4,1),
    sensacion_max_c        numeric(4,1),
    lluvia_mm              numeric(6,2),
    horas_lluvia           numeric(4,1),
    viento_max_kmh         numeric(5,1),
    humedad_media_pct      smallint,
    horas_sol              numeric(4,1),   -- la API lo da en segundos; lo pasamos a horas
    actualizado_en         timestamptz not null default now()
);

-- Con RLS activado, solo entra quien tenga una política (más abajo, el pipeline).
alter table clima.clima_diario enable row level security;

-- Vista mensual: es la que conviene conectar a Power BI o Looker Studio.
create or replace view clima.v_clima_mensual
with (security_invoker = true) as
select
    date_trunc('month', fecha)::date                 as mes,
    extract(year from fecha)::int                    as anio,
    extract(month from fecha)::int                   as mes_num,
    round(avg(temp_max_c), 1)                        as temp_max_promedio,
    round(avg(temp_min_c), 1)                        as temp_min_promedio,
    max(temp_max_c)                                  as temp_max_absoluta,
    round(sum(lluvia_mm), 1)                         as lluvia_total_mm,
    count(*) filter (where lluvia_mm >= 1)           as dias_con_lluvia,
    count(*) filter (where temp_max_c >= 35)         as dias_de_35_o_mas,
    count(*)                                         as dias_con_datos
from clima.clima_diario
group by 1, 2, 3;

-- Usuario propio del pipeline: solo puede leer y escribir en el esquema clima.
-- Se crea sin poder iniciar sesión; la contraseña la pone el dueño de la base con:
--   alter role clima_pipeline with login password '...';
do $$
begin
    if not exists (select from pg_roles where rolname = 'clima_pipeline') then
        create role clima_pipeline nologin;
    end if;
end $$;

revoke all on schema clima from public, anon, authenticated;
grant usage on schema clima to clima_pipeline;
grant select, insert, update on clima.clima_diario to clima_pipeline;
grant select on clima.v_clima_mensual to clima_pipeline;
revoke all on clima.clima_diario, clima.v_clima_mensual from public, anon, authenticated;

-- Única política de RLS: el usuario del pipeline puede leer y escribir la tabla.
drop policy if exists pipeline_lee_y_escribe on clima.clima_diario;
create policy pipeline_lee_y_escribe on clima.clima_diario
    for all to clima_pipeline using (true) with check (true);
