-- Place search: real towns and villages (GeoNames) next to the district entries, plus prefix and fuzzy indexes.

alter table places drop constraint places_kind_check;
alter table places add constraint places_kind_check
    check (kind in ('state', 'district', 'city', 'town', 'village'));

-- geoname_id is null for state and district entries. alt_names holds plain-ASCII spellings (Calcutta, Bombay...).
alter table places add column geoname_id integer unique;
alter table places add column alt_names text not null default '';

create index places_alt_names_trgm on places using gin (alt_names gin_trgm_ops);
-- Typeahead: lower(name) like 'kol%'
create index places_name_prefix on places (lower(name) text_pattern_ops);
