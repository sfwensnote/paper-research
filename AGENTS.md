# Agent Instructions for PaperResearch

This repository contains a multi-service Python application for educational research with AI.

## Project Structure

- `backend/` - FastAPI service (main API server)
- `web_service/` - Flask web visualization service
- `ai_mode/` - AI model configurations and modules
- `education_research/` - Research logic and tools
- `utils/` - Shared utility modules

## Build Commands

Each service has its own dependencies. Install them separately:

```bash
# Backend service
cd backend && pip install -r requirements.txt

# Web service  
cd web_service && pip install -r requirements.txt

# AI mode service
cd ai_mode && pip install -r requirements.txt

# Utils (shared)
pip install -r utils/requirements.txt  # if exists
```

## Run Commands

```bash
# Start backend (FastAPI)
cd backend && python main.py
# or
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Start web service (Flask)
cd web_service && python app.py
# or
flask --app app.py run --host 0.0.0.0 --port 15000

# Start with shell scripts
cd backend && ./start.sh
```

## Test Commands

```bash
# Install pytest first
pip install pytest pytest-asyncio httpx

# Run all tests
pytest

# Run a single test file
pytest tests/test_database.py

# Run a single test function
pytest tests/test_database.py::test_connection

# Run with verbose output
pytest -v

# Run with coverage
pytest --cov=backend --cov=web_service --cov-report=term-missing
```

## Lint/Format Commands

```bash
# Install linting tools
pip install black isort flake8 mypy

# Format code with black
black backend/ web_service/ ai_mode/ utils/

# Sort imports
isort backend/ web_service/ ai_mode/ utils/

# Check style
flake8 backend/ web_service/ ai_mode/ utils/

# Type checking
mypy backend/ web_service/ ai_mode/ utils/
```

## Code Style Guidelines

### Python Style

1. **File Header**: Every Python file must start with:
   ```python
   #!/usr/bin/env python3
   # -*- coding: utf-8 -*-
   """
   Module description in Chinese or English
   """
   ```

2. **Imports** (grouped and ordered):
   ```python
   # 1. Standard library
   import os
   import sys
   from typing import Optional, List, Dict
   
   # 2. Third-party libraries
   from fastapi import FastAPI
   import yaml
   
   # 3. Local modules
   from database import Database
   from utils.es_tools import search
   ```

3. **Naming Conventions**:
   - `snake_case` for functions, variables, modules
   - `CamelCase` for classes
   - `UPPER_CASE` for constants
   - Private methods: `_leading_underscore`

4. **Type Hints**: Use typing annotations for function parameters and returns:
   ```python
   def process_data(data: Dict[str, Any]) -> Optional[Result]:
       ...
   ```

5. **Error Handling**:
   ```python
   try:
       result = risky_operation()
   except SpecificException as e:
       logger.error(f"Operation failed: {e}")
       raise HTTPException(status_code=500, detail=str(e))
   ```

6. **Logging**: Use module-level logger:
   ```python
   import logging
   logger = logging.getLogger(__name__)
   ```

7. **String Formatting**: Use f-strings for all string formatting.

8. **Line Length**: Keep lines under 100 characters when possible.

9. **Indentation**: 4 spaces, no tabs.

10. **Comments**: Use Chinese for business logic comments, English for technical comments.

### Configuration

- Config files are YAML format
- Backend config at `backend/config.yaml` (gitignored, use `config.yaml.example`)
- Never commit credentials or API keys

### Database

- Uses PyMySQL for MySQL connections
- Connection pooling handled in `database.py`
- Always use parameterized queries to prevent SQL injection
