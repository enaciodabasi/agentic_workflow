.PHONY: check test audit install report

check: audit test

test:
	python3 -m unittest discover -s tests -q

audit:
	python3 shared/scripts/context_audit.py --quiet
	python3 shared/scripts/build_agy_agents.py --check

install:
	./install.sh

report:
	python3 shared/scripts/metrics_report.py
