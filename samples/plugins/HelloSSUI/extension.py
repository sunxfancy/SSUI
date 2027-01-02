"""Minimal SSUI API 1.0 plugin. No model or third-party SDK required."""
from fastapi import APIRouter

app = APIRouter()


@app.get("/hello")
def hello(name: str = "SSUI"):
    return {"message": f"Hello, {name}!"}
