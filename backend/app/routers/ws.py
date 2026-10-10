from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from ..db import new_session
from ..deps import user_from_token
from ..models import Role
from ..services.events import bus

router = APIRouter()


@router.websocket("/api/ws")
async def events(ws: WebSocket, token: str = "") -> None:
    """Live document-status events. Browsers can't set headers on a WebSocket, so the JWT comes as
    ?token=. Staff get every event; a patient only events about their own record."""
    with new_session() as db:
        user = user_from_token(db, token)
    if user is None:
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await ws.accept()
    q = bus.subscribe()
    try:
        while True:
            event = await q.get()
            if user.role == Role.patient and event.get("patient_id") != user.patient_id:
                continue
            await ws.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        bus.unsubscribe(q)
