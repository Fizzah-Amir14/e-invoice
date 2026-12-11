.PHONY: install validator test lint format docker-build docker-api docker-demo clean

# Install project and development dependencies
install:
	pip install -r requirements.txt

# Download the KoSIT validator + XRechnung configuration (checksum-verified)
validator:
	bash scripts/fetch_validator.sh validator

# Run automated tests
test:
	python -m pytest -q

# Check code quality
lint:
	ruff check .

# Format Python code
format:
	ruff format .

# Build the Docker image
docker-build:
	docker build -t rechnung2x:latest .

# Run the REST API in Docker (http://localhost:8000/docs)
docker-api:
	docker compose up api

# Run the Gradio demo in Docker (http://localhost:7860)
docker-demo:
	docker compose --profile demo up demo

# Remove Python cache files (works on Windows, macOS and Linux)
clean:
	python -c "import pathlib, shutil; [shutil.rmtree(p) for p in pathlib.Path('.').rglob('__pycache__')]"
