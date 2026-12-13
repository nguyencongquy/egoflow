PYTHON ?= python3
export PYTHONPATH := $(CURDIR)/backend:$(PYTHONPATH)

.PHONY: sample serve serve-api serve-nuscenes test check-js docker-build docker-up clean

sample:
	$(PYTHON) -B -m n1_02b sample --out data/sample-nuscenes

serve: frontend-build
	$(PYTHON) -B -m n1_02b serve --sample

serve-api:
	$(PYTHON) -B -m n1_02b serve --sample --api-only

serve-nuscenes: frontend-build
	$(PYTHON) -B -m n1_02b serve --dataroot data/nuscenes-mini

test:
	$(PYTHON) -B -m compileall -q backend/n1_02b tests
	$(PYTHON) -B -m unittest discover -s tests -v

check-js:
	for f in frontend/src/studio/*.js frontend/src/home/*.js; do node --check "$$f" || exit 1; done

docker-build:
	docker build -t n1-02b:latest .

docker-up:
	docker compose up --build

clean:
	rm -rf __pycache__ backend/n1_02b/__pycache__ tests/__pycache__ build dist *.egg-info

.PHONY: verify frontend-check frontend-build audit
verify: frontend-build
	$(PYTHON) -B -m scripts.verify

frontend-check:
	cd frontend && npm ci && npm run typecheck && npm run lint && npm test && npm run build

frontend-build:
	cd frontend && npm run build

audit:
	mkdir -p artifacts
	@set -eu; dest=$$(mktemp -d "$(CURDIR)/artifacts/audit.XXXXXX"); \
	echo "Replaying the original research in $$dest"; \
	git archive g05-baseline research backend | tar -xf - -C "$$dest"; \
	export NUSCENES_ROOT="$${NUSCENES_ROOT:-$(CURDIR)/data/nuscenes-mini}"; \
	export PYTHON="$$(command -v "$(PYTHON)")"; \
	cd "$$dest/research/guide_v7" && bash ../Audit_before_V12/replay.sh
