# Python interpreter: the project's .venv if it exists, otherwise python3
# (macOS and many Linux distributions do not ship a `python` command).
# Override only on the command line: make <target> PYTHON=/path/to/python
# (a PYTHON environment variable, set by some IDEs/tools, is ignored).
PYTHON := $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; \
	elif command -v python3 >/dev/null 2>&1; then echo python3; \
	else echo python; fi)
ROM := ROMS/invaders/invaders.rom
PY_FILES = $(shell git ls-files '*.py')

.PHONY: venv test test_slow test_roms coverage lint format test_asm run_invaders bot_invaders benchmark screenshots

# Python version for `make venv` when uv is available (uv downloads it if
# needed). Its builds include Tk 9, which the debugger window needs; the
# python3 bundled with Xcode on macOS has Tk 8.5.
VENV_PYTHON := 3.13

# Creates (or recreates) .venv and installs the dependencies: with uv if it
# is installed, otherwise with python3 and pip.
venv:
	@if command -v uv >/dev/null 2>&1; then \
		uv venv --clear --python $(VENV_PYTHON) .venv && \
		uv pip install --python .venv/bin/python -r requirements-dev.txt; \
	else \
		echo "uv not found: using python3 (install uv for Python $(VENV_PYTHON))"; \
		python3 -m venv --clear .venv && \
		.venv/bin/python -m pip install --upgrade pip && \
		.venv/bin/python -m pip install -r requirements-dev.txt; \
	fi
	@.venv/bin/python scripts/check_tk.py

test:
	$(PYTHON) -m unittest discover -s tests -p 'test_*.py'

# Includes CPUTEST (tens of seconds). 8080EXM needs XPIRE_EXM_TESTS=1.
test_slow:
	XPIRE_SLOW_TESTS=1 $(PYTHON) -m unittest discover -s tests -p 'test_*.py'

# Downloads the 8080 diagnostic ROMs used by tests/integration
test_roms:
	$(PYTHON) scripts/fetch_test_roms.py

coverage:
	$(PYTHON) -m coverage run -m unittest discover -s tests -p 'test_*.py'
	$(PYTHON) -m coverage report

lint:
	$(PYTHON) -m black --check .
	$(PYTHON) -m isort --check-only --diff .
	$(PYTHON) -m pyflakes scripts xpire tests

format:
	$(PYTHON) -m autoflake --remove-all-unused-imports --in-place $(PY_FILES)
	$(PYTHON) -m isort $(PY_FILES)
	$(PYTHON) -m black $(PY_FILES)

test_asm:
	$(PYTHON) -m suite8080.asm80 examples/tests.asm -o examples/tests.bin
	$(PYTHON) -m xpire run examples/tests.bin

# Usage: make run_invaders ROM=path/to/invaders.rom
run_invaders:
	@test -f "$(ROM)" || { echo "ROM not found: $(ROM) (use: make run_invaders ROM=path/to/rom)"; exit 1; }
	@$(PYTHON) -c "import click, pygame" 2>/dev/null || { echo "Missing dependencies for $(PYTHON). Run: make venv"; exit 1; }
	@PYGAME_HIDE_SUPPORT_PROMPT=1 $(PYTHON) -m xpire run "$(ROM)"

# Watch a bot play the first wave. Usage: make bot_invaders ROM=path/to/invaders.rom
bot_invaders:
	@test -f "$(ROM)" || { echo "ROM not found: $(ROM) (use: make bot_invaders ROM=path/to/rom)"; exit 1; }
	@$(PYTHON) -c "import pygame, xpire" 2>/dev/null || { echo "Missing dependencies for $(PYTHON). Run: make venv"; exit 1; }
	@$(PYTHON) scripts/invaders_bot.py "$(ROM)"

# Emulator speed without a window (the real machine runs at 60 fps).
# Usage: make benchmark ROM=path/to/invaders.rom
benchmark:
	@test -f "$(ROM)" || { echo "ROM not found: $(ROM) (use: make benchmark ROM=path/to/rom)"; exit 1; }
	@$(PYTHON) scripts/benchmark.py "$(ROM)"

# Render the README screenshots (docs/screenshots) from the ROMs in ROMS/
screenshots:
	$(PYTHON) scripts/screenshots.py ROMS docs/screenshots
