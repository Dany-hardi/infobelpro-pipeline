.PHONY: help install setup run download test clean docker-up docker-down stats

help:
	@echo "InfobelPro Pipeline - Available Commands"
	@echo "========================================"
	@echo ""
	@echo "  make install        - Install Python dependencies"
	@echo "  make setup          - Full setup (install + docker + download)"
	@echo "  make docker-up      - Start ClickHouse container"
	@echo "  make docker-down    - Stop ClickHouse container"
	@echo "  make download       - Download Overture Maps data"
	@echo "  make run            - Run the full pipeline"
	@echo "  make run-sample     - Run on 1000 companies (for testing)"
	@echo "  make stats          - Show match statistics"
	@echo "  make test           - Run tests (when implemented)"
	@echo "  make clean          - Remove generated data and Docker volumes"
	@echo ""

install:
	@echo "Installing dependencies..."
	pip install -e . --break-system-packages

setup: install docker-up
	@echo "Waiting for ClickHouse to initialize..."
	@sleep 15
	@echo "Setup complete!"

docker-up:
	@echo "Starting ClickHouse..."
	docker compose up -d

docker-down:
	@echo "Stopping ClickHouse..."
	docker compose down

download:
	@echo "Downloading Overture Maps data..."
	python scripts/download_overture.py

run: docker-up download
	@echo "Running full pipeline..."
	python main.py run

run-sample: docker-up download
	@echo "Running pipeline on 1000 companies..."
	python main.py run --limit 1000

stats:
	python main.py stats

test:
	@echo "Tests not yet implemented. See README 'With a Week' section."
	# pytest tests/ -v --cov=pipeline

clean:
	@echo "Cleaning up..."
	rm -rf data/overture/
	rm -rf clickhouse-data/
	docker compose down -v
	@echo "Cleanup complete!"
