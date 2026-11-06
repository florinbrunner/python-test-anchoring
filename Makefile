.PHONY: bootstrap check test format audit queue housekeeping
PYTHON ?= .venv/bin/python
bootstrap:
	python3.12 -m venv .venv
	.venv/bin/python -m pip install --require-hashes --no-cache-dir -r requirements/dev.txt
check:
	"$(PYTHON)" scripts/quality.py check
	"$(PYTHON)" -m unittest discover -s tests -v
format:
	"$(PYTHON)" scripts/quality.py format
audit:
	"$(PYTHON)" scripts/quality.py audit
test:
	"$(PYTHON)" -m unittest discover -s tests -v
queue:
	python3 -m coordination.cli status
housekeeping:
	"$(PYTHON)" scripts/housekeeping.py
