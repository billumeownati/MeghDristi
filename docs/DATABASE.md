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
- Boundaries are Survey of India's state and district polygons from the National Water Data Portal
  (nwdp.nwic.gov.in), fetched by `meghdristi data boundaries` and credited on the site. The portal allows free reuse
  with the source acknowledged. The loader refuses records from any other agency.
- Known gaps in that data: 733 districts, so some later splits are missing (Andhra Pradesh has 13, Ladakh 2); a few
  spellings are corrected in `boundaries.py`. Island districts have no IMD grid cell and their pages say so.
- `district_id` is the Local Government Directory code; the two districts published without one start at 1000.
  `census_state` holds the state name as the boundary file spells it.
- To reload after new boundary files: `meghdristi db seed --only geography --force` (forecast grids are indexed by
  `cell_id` and stay), then `meghdristi data web-boundaries`.

## Place search and point forecast

- `places` holds 36 states, 214 districts (only those whose name is not already a town in the same state) and
  7,244 GeoNames towns and villages (`cities1000`, India: places with at least 1,000 people). Kinds by population:
  city 100,000 or more, town 10,000 or more, otherwise village. `alt_names` has plain-ASCII alternate spellings
  (Calcutta, Bombay) so old names find the right place. **GeoNames is CC BY 4.0: show "GeoNames (geonames.org)"
  wherever search results are shown.**
- Reload only this table with `meghdristi db seed --only places` (nothing points at it, forecasts are untouched).
- `GET /api/search?q=&limit=` ranks exact name, then prefix, then trigram match on the name or an alternate
  spelling; ties go to the larger place. Results are cacheable for a day.
- `GET /api/point?lat=&lon=` returns the nearest grid cell (rejected beyond 35 km, so open sea and the Lakshadweep
  and Andaman islands, which have no 0.25 degree land cell, answer 404), the district and state the point itself
  lies in, and for each variable and lead 1-7 the P10/P50/P90 and raw ECMWF values read straight from that cell's
  two bytes in every layer. One database round trip.
