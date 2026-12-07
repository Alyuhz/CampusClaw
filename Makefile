PYTHON ?= .venv/bin/python
UV ?= uv
UV_CACHE_DIR ?= /tmp/campusclaw-uv-cache
GUIDED_ASSISTANT_REPORTS ?= reports/guided-assistant
QUALITY_REPORTS ?= reports/quality

.PHONY: setup run test lint compile secret-scan layout spec-check check check-security dependency-audit

setup:
	UV_CACHE_DIR=$(UV_CACHE_DIR) $(UV) venv .venv --python 3.12 --allow-existing
	UV_CACHE_DIR=$(UV_CACHE_DIR) $(UV) pip install --python $(PYTHON) -r requirements-dev.lock
	git config core.hooksPath .githooks || echo "warning: git config is read-only; enable .githooks manually"

run:
	$(PYTHON) -m flask --app 'campusclaw:create_app()' run --host 127.0.0.1 --port 5000

test:
	$(PYTHON) -m coverage run -m pytest --junitxml=$(GUIDED_ASSISTANT_REPORTS)/pytest.xml
	$(PYTHON) -m coverage json -o $(QUALITY_REPORTS)/coverage.json
	$(PYTHON) -m coverage xml -o $(QUALITY_REPORTS)/coverage.xml
	$(PYTHON) scripts/check_coverage.py $(QUALITY_REPORTS)/coverage.json

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

compile:
	$(PYTHON) -m compileall -q campusclaw tests scripts apitest conftest.py

secret-scan:
	$(PYTHON) scripts/secret_scan.py

layout:
	$(PYTHON) scripts/check_layout.py

spec-check:
	$(PYTHON) scripts/validate_change.py

.PHONY: apitest
apitest:
	$(PYTHON) apitest/run_all.py

check: lint compile test apitest layout secret-scan spec-check

# Security gate: every component must run; a failure cannot be hidden by another success.
SECURITY_ROOT ?= .
AUDIT_OUTPUT ?= $(GUIDED_ASSISTANT_REPORTS)/dependencies-current.json
dependency-audit:
	$(PYTHON) scripts/dependency_audit.py --root "$(SECURITY_ROOT)" --output "$(AUDIT_OUTPUT)"

check-security:
	@result=0; $(PYTHON) scripts/secret_scan.py --root "$(SECURITY_ROOT)" || result=1; \
	$(PYTHON) scripts/dependency_audit.py --root "$(SECURITY_ROOT)" --output "$(AUDIT_OUTPUT)" || result=1; \
	$(PYTHON) -m pytest tests/test_security.py tests/test_security_gate.py tests/test_sec08.py apitest/cases --junitxml=$(GUIDED_ASSISTANT_REPORTS)/security-pytest.xml || result=1; \
	$(PYTHON) -m pytest tests/test_guided_conversations.py tests/test_guidance_evals.py || result=1; \
	exit $$result

.PHONY: image
image:
	$(PYTHON) -m scripts.build_image

# Isolated temporary databases and random credentials; never the running demo database.
.PHONY: check-performance check-risk
check-performance:
	$(PYTHON) -m scripts.bench --duration 2 --warmup 1 --repeats 1 --concurrency 1,4 --output $(QUALITY_REPORTS)/bench
	$(PYTHON) scripts/check_performance.py $(QUALITY_REPORTS)/bench/results.json

check-risk:
	$(PYTHON) -m pytest tests/test_sqlite_concurrency.py tests/test_security.py::test_csrf_concurrent_consume_once tests/test_security.py::test_parallel_initial_migration_is_safe tests/test_learning_support.py::test_learning_migration_and_generation_concurrency apitest/cases/test_account_grade_import.py::test_account_import_concurrent_retry_has_one_exam --junitxml=$(QUALITY_REPORTS)/risk-concurrency.xml
	$(PYTHON) -m pytest tests/test_delivery.py::test_revision_rolls_back_with_audit tests/test_security.py::test_audit_failure_rolls_back_upload apitest/cases/test_account_grade_import.py::test_account_import_errors_are_atomic_and_scoped apitest/cases/test_account_grade_import.py::test_account_import_audit_failure_rolls_back_everything tests/test_query_plans.py --junitxml=$(QUALITY_REPORTS)/risk-transaction.xml
	$(PYTHON) -m pytest tests/test_security.py::test_sec01_matrix tests/test_security.py::test_sec02_both_search_paths tests/test_security.py::test_sec03_no_residual_data tests/test_security.py::test_sec04_direct_session_roles_and_ownership apitest/cases/test_account_grade_import.py --junitxml=$(QUALITY_REPORTS)/risk-authz.xml
