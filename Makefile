.PHONY: migrate lint-yaml regen-golden

migrate:
	alembic revision --autogenerate -m "$(MSG)"

lint-yaml:
	yamllint render.yaml

regen-golden:
	python scripts/regen_golden.py

# Site-wide UI QA (needs a running server + `playwright install chromium`;
# see scripts/ui_qa.py for UI_QA_* env vars).
.PHONY: ui-qa
ui-qa:
	.venv/bin/python scripts/ui_qa.py
