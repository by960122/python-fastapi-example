# 入口保持 `uvicorn main:app` 可用, 实际装配在 app/main.py
from app.main import app

__all__ = ["app"]