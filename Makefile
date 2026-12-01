ADOPTION_PROJECT := $(CURDIR)/src/model-training/adoption_prediction
ADOPTION_DATA_DIR ?= $(CURDIR)/results/petfinder_adoption/preprocessing
ADOPTION_OUTPUT_DIR ?= $(CURDIR)/results/petfinder_adoption/experiments
RUN ?= baseline_v1
ADOPTION_RUN_DIR ?= $(ADOPTION_OUTPUT_DIR)/$(RUN)
DVC_REMOTE ?= adoption
DVC_SITE_CACHE_DIR ?= $(CURDIR)/.dvc/tmp/site-cache
DVC_TARGETS ?= results/petfinder_adoption/preprocessing.dvc $(wildcard results/petfinder_adoption/experiments/*.dvc)
ADOPTION_UV = uv run --project "$(ADOPTION_PROJECT)" --locked
ADOPTION_TRAIN_UV = uv run --directory "$(ADOPTION_PROJECT)" --locked
ADOPTION_DOCKER = python3 src/ml-workflow/adoption_prediction/run_container.py --data-dir "$(abspath $(ADOPTION_DATA_DIR))" --run-dir "$(abspath $(ADOPTION_RUN_DIR))"
export ADOPTION_DATA_DIR ADOPTION_OUTPUT_DIR RUN DVC_SITE_CACHE_DIR

.PHONY: adoption-sync adoption-train-local adoption-evaluate-test-local adoption-predict-local adoption-test-local adoption-workflow-local adoption-evaluate-test adoption-predict adoption-workflow adoption-train adoption-train-bind adoption-test adoption-track adoption-push adoption-pull adoption-status

adoption-sync:
	uv sync --project "$(ADOPTION_PROJECT)" --frozen

adoption-train-local:
	$(ADOPTION_TRAIN_UV) python train.py --data-dir "$(abspath $(ADOPTION_DATA_DIR))" --run-dir "$(abspath $(ADOPTION_RUN_DIR))"

adoption-evaluate-test-local:
	$(ADOPTION_TRAIN_UV) python evaluate_test.py --data-dir "$(abspath $(ADOPTION_DATA_DIR))" --run-dir "$(abspath $(ADOPTION_RUN_DIR))"

adoption-predict-local:
	$(ADOPTION_UV) python src/model-deploy/adoption_prediction/predict.py --model "$(abspath $(ADOPTION_RUN_DIR))/models/baseline_model.joblib" --data-dir "$(abspath $(ADOPTION_DATA_DIR))"

# Software tests use synthetic fixtures; this is separate from model evaluation.
adoption-test-local:
	$(ADOPTION_TRAIN_UV) python -m unittest discover -s tests -v

# Train, then score the frozen model on internal test data.
adoption-workflow-local:
	$(ADOPTION_UV) python src/ml-workflow/adoption_prediction/run.py --data-dir "$(abspath $(ADOPTION_DATA_DIR))" --run-dir "$(abspath $(ADOPTION_RUN_DIR))"

# Model code runs in Docker; the host launcher only manages the container.
adoption-train:
	$(ADOPTION_DOCKER) --stage train

adoption-evaluate-test:
	$(ADOPTION_DOCKER) --stage evaluate-test

adoption-predict:
	$(ADOPTION_DOCKER) --stage predict

adoption-workflow:
	$(ADOPTION_DOCKER) --stage workflow

adoption-train-bind:
	mkdir -p "$(ADOPTION_OUTPUT_DIR)"
	docker compose -f compose.yaml run --build --rm adoption-train

adoption-test:
	docker compose -f compose.yaml build adoption-train
	docker run --rm --entrypoint /app/.venv/bin/python furcast-adoption-training:0.1.0 -m unittest discover -s tests -v

adoption-track:
	$(ADOPTION_UV) dvc add "$(abspath $(ADOPTION_DATA_DIR))" "$(abspath $(ADOPTION_RUN_DIR))"

adoption-push:
	$(ADOPTION_UV) dvc push -r "$(DVC_REMOTE)" $(DVC_TARGETS)

adoption-pull:
	$(ADOPTION_UV) dvc pull -r "$(DVC_REMOTE)" $(DVC_TARGETS)

adoption-status:
	$(ADOPTION_UV) dvc status $(DVC_TARGETS)

.PHONY: run
run:
	bash scripts/run_ms2.sh

# ---------------------------------------------------------------------------
# Full application (frontend + BFF + Gateway + 4 model services) with one command.
# Prerequisites: Docker, and `gcloud auth application-default login` once per machine.
# Everything else (Firebase web config, bucket, signing key, model weights) is automatic.
# ---------------------------------------------------------------------------
FURCAST_ADC_FILE ?= $(HOME)/.config/gcloud/application_default_credentials.json
FURCAST_RUN_UID ?= $(shell id -u)
FURCAST_RUN_GID ?= $(shell id -g)
FRONTEND_PORT ?= 3000
LOCAL_ENV := .furcast-local.env
export FURCAST_ADC_FILE FURCAST_RUN_UID FURCAST_RUN_GID FRONTEND_PORT
APP_COMPOSE = docker compose -p furcast-app --env-file $(LOCAL_ENV) -f compose.inference.yaml -f compose.firebase.yaml

.PHONY: up down logs ps models check-adc

up: check-adc models $(LOCAL_ENV)
	$(APP_COMPOSE) up --build -d
	@echo "FurCast is starting at http://localhost:$(FRONTEND_PORT) (make logs to follow, make down to stop)"

down:
	$(APP_COMPOSE) down

logs:
	$(APP_COMPOSE) logs -f

ps:
	$(APP_COMPOSE) ps

check-adc:
	@test -f "$(FURCAST_ADC_FILE)" || { \
	  echo "Google credentials not found at $(FURCAST_ADC_FILE)."; \
	  echo "Run once: gcloud auth application-default login"; exit 1; }

# Per-machine secret for signed photo links; generated once, never committed.
$(LOCAL_ENV):
	@umask 077 && printf 'FURCAST_MEDIA_SIGNING_KEY=%s\n' "$$(openssl rand -hex 32)" > $@
	@echo "Generated $@"

models: .furcast-serving/sha256.json

.furcast-serving/sha256.json: | check-adc
	mkdir -p .furcast-cache
	docker compose -f compose.models.yaml run --rm --build models-fetch
	rm -rf .furcast-serving
	mv .furcast-cache/serving .furcast-serving
