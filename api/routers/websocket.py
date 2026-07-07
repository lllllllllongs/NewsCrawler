# WebSocket routes for real-time logs
import asyncio
from typing import Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..services import crawler_manager

router = APIRouter(tags=["websocket"])


class ConnectionManager:
    def __init__(self):
        self._connections: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket):
        self._connections.discard(ws)

    async def broadcast(self, message: dict):
        dead = []
        for ws in list(self._connections):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()


async def log_broadcaster():
    queue = crawler_manager.get_log_queue()
    while True:
        try:
            entry = await queue.get()
            await ws_manager.broadcast(entry.model_dump())
        except asyncio.CancelledError:
            break
        except Exception:
            await asyncio.sleep(0.1)


_broadcaster_task: asyncio.Task = None


def start_broadcaster():
    global _broadcaster_task
    if _broadcaster_task is None or _broadcaster_task.done():
        _broadcaster_task = asyncio.create_task(log_broadcaster())


@router.websocket("/ws/logs")
async def websocket_logs(websocket: WebSocket):
    start_broadcaster()
    await ws_manager.connect(websocket)

    try:
        for log in crawler_manager.logs:
            try:
                await websocket.send_json(log.model_dump())
            except Exception:
                return

        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                if data == "ping":
                    await websocket.send_text("pong")
            except asyncio.TimeoutError:
                try:
                    await websocket.send_text("ping")
                except Exception:
                    break
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        ws_manager.disconnect(websocket)
