# Database (Neon Postgres + PostGIS)

Schema: `src/meghdristi/db/migrations/0001_init.sql`. Design: blueprint section 5.2.

## One-time setup (your steps)

1. In the Neon console create a project (any name, nearest region, Postgres 16 or 17). Keep the default database.
2. Open **Connect** and copy the **direct** connection string (turn "Connection pooling" off). It looks like
   `postgresql://user:password@ep-xxxx.region.aws.neon.tech/dbname?sslmode=require`.
3. Save it in `D:\Projects\MeghDrishti\.env` (git-ignored), one line, no spaces around `=`:

   ```
   DATABASE_URL=postgresql://...
   ```

   Do not paste it into chat. The code reads it from the file and never prints it.
4. Later, for the website: in Neon create a role `web_reader`, then add its **pooled** connection string to the
   Vercel project's environment variables as `DATABASE_URL`. The website must not use the owner role.

## Commands

```powershell
uv run --no-sync meghdristi db migrate        # create or update the tables (safe to repeat)
uv run --no-sync meghdristi db seed           # states, districts, cells, places, then the mock forecast
uv run --no-sync meghdristi db grants         # after creating web_reader: read-only access for the website
uv run --no-sync meghdristi db status         # applied migrations and rows per table
```

`db seed --only geography` or `--only mock` loads one part. Seeding geography empties and reloads states, districts,
cells and places, and refuses to run once real forecasts exist unless `--force` is given.

## Notes

- The free plan has a small storage cap (the blueprint budgets 400 MB). Geography is about 3 MB of polygons; the mock
  forecast is about 2 MB.
- `forecast_grids.data` is an Int16 little-endian array over every cell in `cell_id` order (`cell_id` is the position
  in `web/data/cells.json`). Physical value = raw x scale + offset, and -32768 means missing.
- The site reads only the newest `forecast_issues` row with `status = 'live'` (view `latest_issue`). The mock issue is
  dated 2000-01-01, so the first real issue replaces it automatically.
- Never edit an applied migration (its checksum is stored); add `0002_*.sql` instead.
- The boundary files are community-made stand-ins (DataMeet) until Survey of India data is available.
