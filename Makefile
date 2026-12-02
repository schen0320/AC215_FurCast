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

# Full application: thin aliases for ./furcast, which holds the startup logic.
.PHONY: up down logs ps
up down logs ps:
	./furcast $@
