MAP ?= maps/02_priority_vs_restricted.txt

install:
	pip install -r requirements.txt

debug:
	python3 -m pdb -m src $(MAP)

run:
	python3 -m src $(MAP)

demo:
	python3 -m src $(MAP) --animate --delay 0.35

raw:
	python3 -m src $(MAP) --raw

test:
	python3 -m unittest discover -s tests -v

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +

lint:
	python3 -m flake8 src tests
	python3 -m mypy src tests --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

.PHONY: lint clean run demo raw test debug install
