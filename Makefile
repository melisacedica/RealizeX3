.PHONY: help install-p1 install-p2 install-p3 install-all lint format test check-contracts

help:
	@echo "Bicaz Lifeline — Common Commands"
	@echo "  make install-p1      Install Person 1 (InSAR & Hydrology) + dev tools"
	@echo "  make install-p2      Install Person 2 (Spatial GIS) + dev tools"
	@echo "  make install-p3      Install Person 3 (Network Science) + dev tools"
	@echo "  make install-all     Install all role extras + dev tools"
	@echo "  make lint            Run ruff linter"
	@echo "  make format          Format code with ruff"
	@echo "  make test            Run pytest test suite"

install-p1:
	uv pip install -e ".[insar,dev]"

install-p2:
	uv pip install -e ".[gis,dev]"

install-p3:
	uv pip install -e ".[network,dev]"

install-all:
	uv pip install -e ".[all]"

lint:
	ruff check src tests

format:
	ruff format src tests

test:
	pytest -v
