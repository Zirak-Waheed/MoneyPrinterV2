# MoneyPrinterV2 shortcuts. Run `make` to list them.
#
#   make schedule                       3 Shorts, 3 h apart, first one ~1 h from now
#   make schedule START=18:00           18:00, 21:00, 00:00
#   make schedule START="2026-11-26 09:00" COUNT=2 GAP=4
#   make preview                        make the videos only, no upload
#   make retry                          schedule videos left in pending/ after a failed upload

PYTHON := venv/bin/python
PY_SRC := $(PYTHON) -c "import os, sys; sys.path.insert(0, os.path.abspath('src')); exec(sys.argv[1])"

# Optional settings for schedule/preview (empty = script default).
START   ?=
COUNT   ?=
GAP     ?=
SOURCES ?=
ACCOUNT ?=

ARGS := $(if $(START),--start "$(START)") \
        $(if $(COUNT),--count $(COUNT)) \
        $(if $(GAP),--gap $(GAP)) \
        $(if $(SOURCES),--sources $(SOURCES)) \
        $(if $(ACCOUNT),--account $(ACCOUNT))

.DEFAULT_GOAL := help
.PHONY: help schedule preview retry pending topics news logs preflight app clean

help: ## List the available commands
	@echo "Usage: make <command> [START=HH:MM] [COUNT=3] [GAP=3] [SOURCES=queue,news,queue]"
	@echo
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

schedule: ## Make the Shorts and schedule them on YouTube
	@scripts/schedule_shorts.sh $(ARGS)

preview: ## Make the Shorts without uploading (uses up their topics)
	@scripts/schedule_shorts.sh --prepare-only $(ARGS)

retry: ## Schedule the Shorts in pending/ (made earlier but not uploaded)
	@scripts/schedule_shorts.sh --upload-pending $(ARGS)

pending: ## List the Shorts waiting in pending/
	@$(PY_SRC) "from schedule_batch import load_pending; items = load_pending(); print(f'{len(items)} pending'); [print(f\"- {i['title']}  (made {i['prepared_at']})\") for i in items]"

topics: ## Show how many queued topics are left and the next 5
	@$(PY_SRC) "from topic_queue import remaining_topics; print(f'{remaining_topics()} topics left')"
	@grep -vE '^\s*(#|$$)' topics.txt | head -5 | sed 's/^/  - /'

news: ## List recent AI headlines from the news feeds (read-only)
	@$(PY_SRC) "from news import fetch_headlines; [print(f\"- {h['title']} ({h['source']})\") for h in fetch_headlines()[:15]]"

logs: ## Show the latest schedule log
	@latest=$$(ls -t logs/schedule-*.log 2>/dev/null | head -1); \
	if [ -n "$$latest" ]; then echo "== $$latest"; cat "$$latest"; else echo "No schedule logs yet."; fi

preflight: ## Check that config, Ollama, ImageMagick and keys are set up
	@$(PYTHON) scripts/preflight_local.py

app: ## Start the original interactive menu
	@$(PYTHON) src/main.py

clean: ## Delete leftover temp media in .mp (keeps account and history files)
	@find .mp -maxdepth 1 -type f ! -name '*.json' -print -delete
