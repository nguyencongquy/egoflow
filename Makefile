PYTHON ?= python3

.PHONY: sample serve serve-nuscenes test check-js docker-build docker-up clean

sample:
	$(PYTHON) -B -m n1_02b sample --out data/sample-nuscenes

serve:
	$(PYTHON) -B -m n1_02b serve --sample

serve-nuscenes:
	$(PYTHON) -B -m n1_02b serve --dataroot data/nuscenes-mini

test:
	$(PYTHON) -B -m compileall -q n1_02b tests
	$(PYTHON) -B -m unittest discover -s tests -v

check-js:
	for f in n1_02b/web/js/*.js; do node --check "$$f" || exit 1; done

docker-build:
	docker build -t n1-02b:latest .

docker-up:
	docker compose up --build

clean:
	rm -rf __pycache__ n1_02b/__pycache__ tests/__pycache__ build dist *.egg-info

.PHONY: verify frontend-check audit
verify:
	$(PYTHON) -B -m unittest discover -s tests
	node --test tests/*.mjs
	$(PYTHON) -B scripts/check_snapshot.py

frontend-check:
	cd frontend && npm ci && npm run typecheck && npm run lint && npm run build

audit:
	cd research/guide_v7 && PYTHON="$(PYTHON)" bash ../Audit_before_V12/replay.sh
