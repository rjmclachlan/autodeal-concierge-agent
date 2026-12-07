.PHONY: install seed inspect lint test eval web server chat docker-build

PYTHON := .venv/bin/python
PYTEST := .venv/bin/pytest
RUFF := .venv/bin/ruff
ADK := .venv/bin/adk

install:
	python3.13 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev]"

seed:
	$(PYTHON) cli.py seed

inspect:
	$(PYTHON) cli.py inspect

lint:
	$(RUFF) check .
	$(RUFF) format --check .

test:
	$(PYTEST) -v --cov=autodeal_agent --cov-report=term-missing

eval:
	$(ADK) eval autodeal_agent tests/eval/autodeal.evalset.json --config_file_path tests/eval/test_config.json

web:
	$(ADK) web .

server:
	.venv/bin/uvicorn server:app --host 0.0.0.0 --port 8080 --reload

chat:
	$(PYTHON) cli.py chat

docker-build:
	docker build -t autodeal-concierge-agent:latest .
