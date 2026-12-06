.PHONY: run test benchmark

run:
	python -m market_maker.main --mode replay --data data/sample/events.jsonl

test:
	pytest -q

benchmark:
	python scripts/benchmark.py --data data/sample/events.jsonl
