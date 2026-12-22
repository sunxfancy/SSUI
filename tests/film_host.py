"""Isolated loopback host for the browser test."""
import tempfile
import asyncio
import os
from contextlib import asynccontextmanager
import sys
import uvicorn
from fastapi import FastAPI
from server.film import mount_film


@asynccontextmanager
async def real_host(app):
    from tests.film_real import Executor, ScriptService, TorchDevice
    from ss_executor.scheduler import TaskScheduler
    TorchDevice.config.device = "cuda"
    os.environ.update(SSUI_SCHEDULER_HOST="127.0.0.1", SSUI_SCHEDULER_PORT="0")
    scheduler = TaskScheduler()
    await scheduler.start()
    port = scheduler.server.sockets[0].getsockname()[1]
    worker = asyncio.create_task(Executor(f"ws://127.0.0.1:{port}").connect())
    try:
        for _ in range(200):
            if scheduler.executors:
                break
            await asyncio.sleep(.05)
        else:
            raise RuntimeError("Executor registration timed out")
        app.state.script_service = ScriptService(scheduler)
        yield
    finally:
        await scheduler.stop()
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        app = FastAPI(lifespan=real_host if "--real" in sys.argv else None)
        mount_film(app, tmp)
        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
