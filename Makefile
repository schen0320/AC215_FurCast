ADOPTION_DATA_DIR ?= $(CURDIR)/Data_ingestion_and_preprocessing/FurCast_Data_Starter/results/petfinder_adoption
ADOPTION_OUTPUT_DIR ?= $(CURDIR)/outputs/adoption_training
ADOPTION_RUN_DIR ?=
export ADOPTION_DATA_DIR ADOPTION_OUTPUT_DIR

.PHONY: adoption-train adoption-train-bind adoption-test adoption-train-local adoption-test-local adoption-evaluate-test breed-run breed-api

# Full breed verification: tests, image audit, external set, Oxford test set.
# Set OXFORD_IMAGE_ROOT to the extracted dataset root containing images/.
breed-run:
	bash scripts/run_breed_containers.sh

breed-api:
	TEAM_OUTPUT_ROOT="$${TEAM_OUTPUT_ROOT:-$(CURDIR)/artifacts/breed-api}" \
	TEAM_MODELS_ROOT="$${TEAM_MODELS_ROOT:-$(CURDIR)/artifacts/breed-api}" \
	DATA_ROOT="$${DATA_ROOT:-$(CURDIR)/artifacts/team-inputs}" \
	SOURCE_ROOT="$${SOURCE_ROOT:-$(CURDIR)/artifacts/drive-handoff/starter}" \
	docker compose --profile api up --build breed-api

# Copy prepared inputs to a temporary container; works with external drives too.
adoption-train:
	python3 scripts/run_adoption_container.py --data-dir "$(ADOPTION_DATA_DIR)" --output-dir "$(ADOPTION_OUTPUT_DIR)"

# Optional direct mounts for hosts with Docker folder sharing configured.
adoption-train-bind:
	mkdir -p "$(ADOPTION_OUTPUT_DIR)"
	docker compose -f docker-compose.yml run --build --rm model-training

adoption-test:
	docker build -t furcast-adoption-training:0.1.0 src/model-training
	docker run --rm --entrypoint /app/.venv/bin/python furcast-adoption-training:0.1.0 -m unittest discover -s tests -v

# Use uv directly when Docker is not needed.
adoption-train-local:
	cd src/model-training && uv run --locked python -m adoption_training --data-dir "$(ADOPTION_DATA_DIR)" --output-dir "$(ADOPTION_OUTPUT_DIR)"

adoption-test-local:
	cd src/model-training && uv run --locked python -m unittest discover -s tests -v

# Score a frozen model on held-out data; adoption-test above runs software tests.
adoption-evaluate-test:
	@test -n "$(ADOPTION_RUN_DIR)" || (echo 'Set ADOPTION_RUN_DIR to the saved training run directory.' >&2; exit 2)
	cd src/model-training && uv run --locked python -m adoption_training.evaluate_test --run-dir "$(abspath $(ADOPTION_RUN_DIR))" --data-dir "$(ADOPTION_DATA_DIR)"
