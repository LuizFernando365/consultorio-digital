"""Servidor web. Rodar com: .venv\\Scripts\\uvicorn app.main:app --reload"""

from fastapi import FastAPI

app = FastAPI(title="Consultório Digital")


@app.get("/saude")
def saude() -> dict:
    """Rota simples para conferir se o servidor está no ar."""
    return {"status": "ok"}
