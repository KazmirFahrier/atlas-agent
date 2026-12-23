.PHONY: install lock seed run test eval lint docker

install:
	pip install -c requirements.lock -e ".[dev]"

lock:
	uv pip compile pyproject.toml --extra dev --universal --python-version 3.10 --upgrade -o requirements.lock

seed:
	python data/seed.py

run:
	python -m orchestrator.agent "$(Q)"

test:
	pytest -q

eval:
	python -m eval.run

lint:
	ruff check .

docker:
	docker build -t atlas-agent .
