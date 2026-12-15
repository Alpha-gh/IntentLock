.PHONY: setup test lint bench dev web build

setup:
	pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check src tests

bench:
	@echo "bench target is implemented by P2"

dev:
	@echo "dev target is implemented by P3"

web:
	@echo "web target is implemented by P3"

build:
	@echo "build target is implemented by P3"
