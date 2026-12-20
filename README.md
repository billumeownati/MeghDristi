# MeghDrishti (मेघदृष्टि)

Geospatial ML platform for India: weather forecasting, downscaling and extreme-weather risk, with a public map website.
The plan is in [docs/BLUEPRINT.md](docs/BLUEPRINT.md).

## Quick start

```powershell
uv sync --extra geo --extra stats --extra ml
uv run meghdrishti data indices
uv run pytest
```

Data is never committed; `data/catalog.yaml` records source, licence, date and checksum of every downloaded file.
