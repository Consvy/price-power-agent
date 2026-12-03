.PHONY: help all test eval demo inspect clean verify

PY ?= python3

help:
	@echo "make test     跑 22 条冒烟测试"
	@echo "make eval     跑 10 条 Mini Eval（写入 evaluation/eval_run_result.md）"
	@echo "make demo     端到端跑一遍，报告落在 output/"
	@echo "make inspect  日级合规巡检"
	@echo "make verify   test + eval，CI 用的就是这条"
	@echo "make clean    清掉缓存和临时报告"

all: verify

test:
	$(PY) -m unittest discover -s tests -v

eval:
	$(PY) scripts/run_eval.py --write

demo:
	$(PY) -m simulation.cli demo

inspect:
	$(PY) -m simulation.cli inspect

verify: test eval

clean:
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
	rm -rf output/*.md
