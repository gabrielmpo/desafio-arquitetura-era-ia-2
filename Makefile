.PHONY: suite gate

suite:
	python3 evals/run.py --out evals/reports/latest.json

gate:
	python3 evals/gate.py
