PYTHON ?= $(CURDIR)/.venv/bin/python
BACKEND := backend

.PHONY: install test lint format run migrate revision docker-up docker-down

install:
	$(PYTHON) -m pip install -r $(BACKEND)/requirements/dev.txt

test:
	cd $(BACKEND) && $(PYTHON) -m pytest

lint:
	cd $(BACKEND) && $(PYTHON) -m ruff check .

format:
	cd $(BACKEND) && $(PYTHON) -m ruff format .

run:
	cd $(BACKEND) && $(PYTHON) -m flask --app wsgi run --debug

migrate:
	cd $(BACKEND) && $(PYTHON) -m flask --app wsgi db upgrade

revision:
	cd $(BACKEND) && $(PYTHON) -m flask --app wsgi db revision --autogenerate -m "$(m)"

docker-up:
	docker compose up --build

docker-down:
	docker compose down
