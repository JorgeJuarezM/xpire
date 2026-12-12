PYTHON ?= python
ROM ?= drafts/invaders.com
PY_FILES = $(shell git ls-files '*.py')

.PHONY: test coverage lint format test_asm run_invaders

test:
	$(PYTHON) -m unittest discover -s tests -p 'test_*.py'

coverage:
	coverage run -m unittest discover -s tests -p 'test_*.py'
	coverage report

lint:
	black --check .
	isort --check-only --diff .
	pyflakes main.py setup.py xpire tests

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
