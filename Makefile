.PHONY: install check lint format test imports doctor

install:
	uv sync

check: lint imports test

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

format:
	uv run ruff check --fix src tests
	uv run ruff format src tests

imports:
	uv run lint-imports

test:
	uv run pytest

doctor:
	uv run inferbox doctor
