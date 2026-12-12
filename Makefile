PYTHON ?= python3
# Several numerical and formal checks use Python assertions.
unexport PYTHONOPTIMIZE
RUN = $(PYTHON) -B
.PHONY: quick check rtl model trace formal sim carryin registers
.NOTPARALLEL:

quick: model trace

check: quick formal carryin sim registers

rtl:
	$(RUN) tools/generate.py

model:
	$(RUN) model/arithmetic.py
	$(RUN) tools/examples.py
	$(RUN) tools/tree_certificate.py

trace:
	$(RUN) tools/trace.py

formal:
	$(RUN) tools/prove.py

carryin:
	$(RUN) tools/carryin.py

sim:
	$(RUN) tools/simulate.py

registers:
	$(RUN) tools/registers.py
