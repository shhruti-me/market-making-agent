.PHONY: run test benchmark

run:
	PYTHONPATH=src python -m market_maker.main --mode replay --data data/sample/events.jsonl

test:
	pytest -q

benchmark:
	PYTHONPATH=src python scripts/benchmark.py --data data/sample/events.jsonl
