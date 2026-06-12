from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from typing import Dict, List
import json

app = FastAPI()

class RoomManager:
    def __init__(self):
        self.rooms:   Dict[str, List[WebSocket]] = {}
        self.history: Dict[str, List[dict]]      = {}

    def join(self, room_id: str, ws: WebSocket):
        if room_id not in self.rooms:
            self.rooms[room_id]   = []
            self.history[room_id] = []
        self.rooms[room_id].append(ws)

    def leave(self, room_id: str, ws: WebSocket):
        if ws in self.rooms.get(room_id, []):
            self.rooms[room_id].remove(ws)

    def save_stroke(self, room_id: str, msg: dict):
        if msg.get('type') == 'stroke':
            self.history[room_id].append(msg)
        elif msg.get('type') == 'clear':
            self.history[room_id] = []

    async def broadcast(self, room_id: str, message: dict, exclude: WebSocket = None):
        data = json.dumps(message)
        for client in list(self.rooms.get(room_id, [])):
            if client != exclude:
                try:
                    await client.send_text(data)
                except Exception:
                    pass

    async def send_history(self, room_id: str, ws: WebSocket):
        strokes = self.history.get(room_id, [])
        await ws.send_text(json.dumps({'type': 'history', 'strokes': strokes}))


manager = RoomManager()

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")


@app.websocket("/ws/{room_id}/{user_id}")
async def ws_endpoint(ws: WebSocket, room_id: str, user_id: str):
    await ws.accept()
    manager.join(room_id, ws)
    await manager.send_history(room_id, ws)          # replay past strokes for late joiners
    await manager.broadcast(room_id, {'type': 'user_joined', 'user_id': user_id}, exclude=ws)
    try:
        while True:
            data = await ws.receive_text()
            msg  = json.loads(data)
            msg['user_id'] = user_id
            manager.save_stroke(room_id, msg)
            await manager.broadcast(room_id, msg, exclude=ws)
    except WebSocketDisconnect:
        manager.leave(room_id, ws)
        await manager.broadcast(room_id, {'type': 'user_left', 'user_id': user_id})
