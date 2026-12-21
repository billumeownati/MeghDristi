-- Re-runnable. The website connects with a read-only role named web_reader; create that role first (Neon console
-- -> Roles, or `create role web_reader login password '...'` as the owner), then run `meghdristi db grants`.
-- If the role does not exist this does nothing.
do $$
begin
    if exists (select from pg_roles where rolname = 'web_reader') then
        grant usage on schema public to web_reader;
        grant select on all tables in schema public to web_reader;
        alter default privileges in schema public grant select on tables to web_reader;
        revoke all on schema_migrations from web_reader;
    end if;
end
$$;
