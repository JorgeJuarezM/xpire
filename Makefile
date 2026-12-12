PYTHON ?= python
ROM ?= drafts/invaders.com
PY_FILES = $(shell git ls-files '*.py')

.PHONY: test test_slow test_roms coverage lint format test_asm run_invaders

test:
	$(PYTHON) -m unittest discover -s tests -p 'test_*.py'

# Includes CPUTEST (tens of seconds). 8080EXM needs XPIRE_EXM_TESTS=1.
test_slow:
	XPIRE_SLOW_TESTS=1 $(PYTHON) -m unittest discover -s tests -p 'test_*.py'

# Downloads the 8080 diagnostic ROMs used by tests/integration
test_roms:
	$(PYTHON) scripts/fetch_test_roms.py

coverage:
	coverage run -m unittest discover -s tests -p 'test_*.py'
	coverage report

lint:
	black --check .
	isort --check-only --diff .
	pyflakes main.py setup.py scripts xpire tests

format:
	autoflake --remove-all-unused-imports --in-place $(PY_FILES)
	isort $(PY_FILES)
	black $(PY_FILES)

test_asm:
	asm80 examples/tests.asm -o examples/tests.bin
	$(PYTHON) main.py run examples/tests.bin

# Usage: make run_invaders ROM=path/to/invaders.com
run_invaders:
	@test -f "$(ROM)" || { echo "ROM not found: $(ROM) (use: make run_invaders ROM=path/to/rom)"; exit 1; }
	@PYGAME_HIDE_SUPPORT_PROMPT=1 $(PYTHON) main.py run "$(ROM)"
