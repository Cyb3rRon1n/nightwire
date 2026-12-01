"""/train/api/ for AI Lab: start {mode, minutes, focus}, pause, resume, stop, status. Thin: the Trainer decides."""
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


class Start(BaseModel):
    mode: Literal["pictures", "game"]
    minutes: Literal[15, 30, 60]
    focus: str | None = None


def create_app(trainer) -> FastAPI:
    app = FastAPI()

    @app.get("/train/api/status")
    async def status() -> dict:
        return trainer.status()

    @app.post("/train/api/start")
    async def start(body: Start) -> dict:
        r = await trainer.start(body.mode, body.minutes, body.focus)
        if not r["ok"]:
            raise HTTPException(409, r["why"])
        return r

    @app.post("/train/api/pause")
    async def pause() -> dict:
        trainer.pause()
        return {"ok": True}

    @app.post("/train/api/resume")
    async def resume() -> dict:
        r = await trainer.resume()
        if not r["ok"]:
            raise HTTPException(409, r["why"])
        return r

    @app.post("/train/api/stop")
    async def stop() -> dict:
        await trainer.stop()
        return {"ok": True}

    return app
