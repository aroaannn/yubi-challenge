PY ?= python3
.PHONY: run test docker install
install:
	$(PY) -m pip install -r requirements.txt
run:            ## end-to-end demo + benchmark (~1 min)
	PYTHONPATH=src $(PY) -m yubi_bond.cli run
test:
	PYTHONPATH=src $(PY) -m pytest
docker:         ## same as `make run`, inside the pinned container
	docker build -t yubi-bond . && docker run --rm yubi-bond
