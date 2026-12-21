-- MeghDristi database, blueprint section 5.2.
-- Plain SQL, applied in order by `meghdristi db migrate`. Never edit an applied migration: add a new file.

create extension if not exists postgis;
create extension if not exists pg_trgm;

-- ---------------------------------------------------------------------------------------------------------------
-- Geography: loaded once, read by the website.
-- ---------------------------------------------------------------------------------------------------------------

create table states (
    state_id integer primary key,
    slug     text not null unique,
    name     text not null unique,
    geom     geometry(MultiPolygon, 4326) not null
);
create index states_geom_gix on states using gist (geom);

create table districts (
    district_id  integer primary key,          -- the 2011 census district code, stable across reloads
    slug         text not null unique,         -- "<district>-<state>", used in /district/[slug]
    name         text not null,
    state_id     integer not null references states (state_id),
    census_state text,                         -- state name as the 2011 census boundary file has it
    geom         geometry(MultiPolygon, 4326) not null
);
create index districts_geom_gix on districts using gist (geom);
create index districts_state_ix on districts (state_id);
create index districts_name_trgm on districts using gin (name gin_trgm_ops);

-- One row per IMD 0.25 degree land cell. cell_id is the position in the grid order, so a forecast_grids blob
-- is an array indexed by cell_id.
create table cells (
    cell_id      integer primary key,
    lat          real not null,
    lon          real not null,
    geom         geometry(Point, 4326) not null,
    state_id     integer references states (state_id),
    district_id  integer references districts (district_id),
    elevation_m  real,
    slope_deg    real,
    built_frac   real,                         -- GHSL built-up surface fraction, 2020
    landcover    jsonb,                        -- ESA WorldCover class fractions
    unique (lat, lon)
);
create index cells_geom_gix on cells using gist (geom);
create index cells_district_ix on cells (district_id);

-- Gazetteer for search. Starts as district centroids; real city and town data comes later.
create table places (
    place_id    integer generated always as identity primary key,
    name        text not null,
    kind        text not null check (kind in ('district', 'city', 'town', 'village')),
    state_id    integer references states (state_id),
    district_id integer references districts (district_id),
    population  integer,
    source      text not null,
    geom        geometry(Point, 4326) not null
);
create index places_geom_gix on places using gist (geom);
create index places_name_trgm on places using gin (name gin_trgm_ops);

-- ---------------------------------------------------------------------------------------------------------------
-- Forecasts: one issue per day. The site only ever reads the newest issue whose status is 'live'.
-- ---------------------------------------------------------------------------------------------------------------

create table forecast_issues (
    issue_id      integer generated always as identity primary key,
    issued_at     timestamptz not null unique,
    model_version text not null,
    ecmwf_run     timestamptz,
    status        text not null default 'loading' check (status in ('loading', 'live', 'retired', 'failed')),
    is_mock       boolean not null default false,
    created_at    timestamptz not null default now(),
    loaded_at     timestamptz
);
create index forecast_issues_live_ix on forecast_issues (issued_at desc) where status = 'live';

-- Int16 little-endian array over every cell in cell_id order. Physical value = raw * scale + "offset".
-- -32768 means missing.
create table forecast_grids (
    issue_id  integer not null references forecast_issues (issue_id) on delete cascade,
    variable  text not null check (variable in ('tmax', 'tmin', 'rain', 'rh', 'wind', 'mslp')),
    lead      smallint not null check (lead between 1 and 16),
    product   text not null check (product ~ '^(ml_p(10|50|90)|ecmwf_raw|risk_[a-z0-9_]+)$'),
    n_cells   integer not null,
    scale     real not null,
    "offset"  real not null default 0,
    data      bytea not null,
    primary key (issue_id, variable, lead, product),
    check (octet_length(data) = 2 * n_cells)
);

-- Per-district summary for one issue. payload: { "<variable>": [ {"lead": 1, "p10": .., "p50": .., "p90": ..,
-- "raw": .., "risk": {"<hazard>": probability}} ] }.
create table forecast_districts (
    issue_id    integer not null references forecast_issues (issue_id) on delete cascade,
    district_id integer not null references districts (district_id),
    payload     jsonb not null,
    primary key (issue_id, district_id)
);

-- Top-3 drivers per cell and lead, rolling seven days.
create table explanations (
    issue_id integer not null references forecast_issues (issue_id) on delete cascade,
    cell_id  integer not null references cells (cell_id),
    lead     smallint not null,
    drivers  jsonb not null,
    primary key (issue_id, cell_id, lead)
);

-- ---------------------------------------------------------------------------------------------------------------
-- Track record, research layers and models.
-- ---------------------------------------------------------------------------------------------------------------

create table verification (
    valid_date    date not null,
    variable      text not null,
    lead          smallint not null,
    region        text not null default 'india',
    model_version text not null,
    n             integer not null,
    rmse          real,
    bias          real,
    crps          real,
    coverage      real,                        -- share of observations inside the P10-P90 band
    primary key (valid_date, variable, lead, region, model_version)
);

create table analysis_layers (
    layer_key  text primary key,               -- e.g. 'trend_tmax_1981_2025'
    title      text not null,
    kind       text not null,
    meta       jsonb not null default '{}',
    data       bytea,
    created_at timestamptz not null default now()
);

create table model_registry (
    model_id      integer generated always as identity primary key,
    version       text not null unique,
    trained_from  date,
    trained_to    date,
    metrics       jsonb not null default '{}',
    artifact_url  text,
    is_current    boolean not null default false,
    created_at    timestamptz not null default now()
);
create unique index model_registry_one_current_ix on model_registry (is_current) where is_current;

-- ---------------------------------------------------------------------------------------------------------------
-- Helpers the website and the pipeline use.
-- ---------------------------------------------------------------------------------------------------------------

create view latest_issue as
    select * from forecast_issues where status = 'live' order by issued_at desc limit 1;

-- Nightly retention: drop real forecast issues older than the window. Their rows cascade; the bundle is archived
-- in GitHub Releases. Returns how many issues were removed.
create function prune_old_issues(keep interval default interval '90 days') returns integer
language sql as $$
    with gone as (
        delete from forecast_issues
        where not is_mock and issued_at < now() - keep
        returning 1
    )
    select count(*)::integer from gone;
$$;
