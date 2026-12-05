.PHONY: run down logs test benchmark seed build-frontend dev-local

# One-command Docker Compose execution: builds and starts Postgres, Redis, API, Workers, and Dashboard
run:
	@if [ ! -f .env ] && [ -f .env.example ]; then cp .env.example .env; fi
	docker compose up --build -d
	@echo "VoiceGuard AI is running:"
	@echo "  Dashboard: http://localhost:3000"
	@echo "  API Docs:  http://localhost:8000/docs"
	@echo "  Health:    http://localhost:8000/health"

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=100

test:
	pytest -v

benchmark:
	python -m scripts.run_benchmarks

seed:
	python -m scripts.seed_data --output data/sample_conversations.json --count 120 --api-url http://localhost:8000

build-frontend:
	cd frontend && npm install && npm run build

dev-local:
	uvicorn src.main:app --host 0.0.0.0 --port 8000
