# Linux/macOS/CI convenience. On Windows without make, run the `uv run ...` commands directly.
.PHONY: setup data test lint

setup:
	uv sync --extra geo --extra stats --extra ml

data:
	uv run meghdristi data indices

test:
	uv run pytest -m "not network"

lint:
	uv run ruff check .
