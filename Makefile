.PHONY: check test queue
check:
	python3 -m unittest discover -s tests -v
	python3 scripts/check_repo.py
test:
	python3 -m unittest discover -s tests -v
queue:
	python3 -m coordination.cli status
