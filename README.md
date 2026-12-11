# Agent API

A small FastAPI application with a layered layout.

## Run locally

```powershell
python -m pip install -r requirements.txt
python main.py
```

The API listens on port `5000`. Visit `http://localhost:5000/docs` for the
interactive API docs, or try `http://localhost:5000/hello?name=Codex`.

## Layout

- `src/routers`: HTTP routes
- `src/schemas`: Pydantic request and response models
- `src/services`: application logic
- `src/utils`: shared utility functions
- `src/helpers`: reserved for helpers needed by service classes
