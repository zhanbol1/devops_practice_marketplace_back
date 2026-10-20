import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import func, over
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.core.security import get_current_user
from app.db.models import ChatRoom, Item, Message, Profile
from app.db.session import get_db
from app.schemas.chat import ChatRoomCreate, ChatRoomResponse, MessageResponse

logger = logging.getLogger("uvicorn.error")

router = APIRouter()


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[uuid.UUID, list[WebSocket]] = {}
        self.active_users: dict[uuid.UUID, list[uuid.UUID]] = {}

    async def connect(self, websocket: WebSocket, room_id: uuid.UUID, user_id: uuid.UUID | None = None):
        await websocket.accept()
        if room_id not in self.active_connections:
            self.active_connections[room_id] = []
        self.active_connections[room_id].append(websocket)

        if user_id:
            if room_id not in self.active_users:
                self.active_users[room_id] = []
            self.active_users[room_id].append(user_id)

    def disconnect(self, websocket: WebSocket, room_id: uuid.UUID, user_id: uuid.UUID | None = None):
        if room_id in self.active_connections:
            if websocket in self.active_connections[room_id]:
                self.active_connections[room_id].remove(websocket)
            if not self.active_connections[room_id]:
                del self.active_connections[room_id]

        if user_id and room_id in self.active_users:
            if user_id in self.active_users[room_id]:
                self.active_users[room_id].remove(user_id)
            if not self.active_users[room_id]:
                del self.active_users[room_id]

    def is_user_active_in_room(self, room_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        return room_id in self.active_users and user_id in self.active_users[room_id]

    async def broadcast(self, message: dict, room_id: uuid.UUID):
        if room_id in self.active_connections:
            for connection in self.active_connections[room_id]:
                await connection.send_text(json.dumps(message))


manager = ConnectionManager()


@router.post("", response_model=ChatRoomResponse, status_code=status.HTTP_201_CREATED)
async def create_chat_room(
    chat_in: ChatRoomCreate,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Fetch item details
    item_result = await db.execute(select(Item).where(Item.id == chat_in.item_id))
    item = item_result.scalars().first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    if item.seller_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot chat with yourself about your own item",
        )

    # A person only ever has one chat room with another person, no matter how
    # many different items they discuss — so look this up by the pair of
    # participants (in either buyer/seller order), not by item.
    existing_result = await db.execute(
        select(ChatRoom).where(
            ((ChatRoom.buyer_id == current_user.id) & (ChatRoom.seller_id == item.seller_id))
            | ((ChatRoom.buyer_id == item.seller_id) & (ChatRoom.seller_id == current_user.id))
        )
    )
    room = existing_result.scalars().first()

    if room:
        # Reusing an existing thread: point it at the item just being
        # discussed, and un-hide it for whichever side re-initiated it.
        room.item_id = item.id
        if room.buyer_id == current_user.id:
            room.buyer_deleted_at = None
        else:
            room.seller_deleted_at = None
        db.add(room)
        await db.commit()
        # `updated_at` is server-computed (onupdate=func.now()), so it's left
        # expired after the UPDATE above; refresh explicitly rather than
        # relying on implicit lazy-loading, which isn't safe on an async
        # session (see the item_id `MissingGreenlet` this generated).
        await db.refresh(room)
    else:
        room = ChatRoom(
            item_id=chat_in.item_id,
            buyer_id=current_user.id,
            seller_id=item.seller_id,
        )
        db.add(room)
        await db.commit()

    # `item` is the row this room now points at either way (the session has
    # expire_on_commit=False, so `room`'s plain columns above are safe to
    # read post-commit, but its `item` relationship may still be the stale
    # pre-update value or unloaded — use the ORM object already fetched at
    # the top of this function instead of touching that relationship).

    last_msg_resp = None

    if chat_in.initial_message:
        db_message = Message(room_id=room.id, sender_id=current_user.id, text=chat_in.initial_message)
        db.add(db_message)
        await db.commit()
        await db.refresh(db_message)
        last_msg_resp = MessageResponse(
            id=db_message.id,
            room_id=db_message.room_id,
            sender_id=db_message.sender_id,
            text=db_message.text,
            image_url=db_message.image_url,
            image_deleted=db_message.image_deleted,
            created_at=db_message.created_at,
        )
    else:
        msg_result = await db.execute(
            select(Message).where(Message.room_id == room.id).order_by(Message.created_at.desc()).limit(1)
        )
        last_msg = msg_result.scalars().first()
        if last_msg:
            last_msg_resp = MessageResponse(
                id=last_msg.id,
                room_id=last_msg.room_id,
                sender_id=last_msg.sender_id,
                text=last_msg.text,
                image_url=last_msg.image_url,
                image_deleted=last_msg.image_deleted,
                created_at=last_msg.created_at,
            )

    return ChatRoomResponse(
        id=room.id,
        item_id=room.item_id,
        buyer_id=room.buyer_id,
        seller_id=room.seller_id,
        created_at=room.created_at,
        updated_at=room.updated_at,
        item=item,
        last_message=last_msg_resp,
        unread_count=0,
    )


@router.get("", response_model=list[ChatRoomResponse])
async def list_chats(
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Fetch all active rooms for the user, excluding ones this user deleted
    # (the other participant, if any, still sees them).
    result = await db.execute(
        select(ChatRoom)
        .where(
            ((ChatRoom.buyer_id == current_user.id) & (ChatRoom.buyer_deleted_at.is_(None)))
            | ((ChatRoom.seller_id == current_user.id) & (ChatRoom.seller_deleted_at.is_(None)))
        )
        .options(selectinload(ChatRoom.item))
    )
    rooms = result.scalars().all()

    if not rooms:
        return []

    # Fetch the latest message per room in a single query using a window function
    room_ids = [room.id for room in rooms]
    row_number = over(
        func.row_number(),
        partition_by=Message.room_id,
        order_by=Message.created_at.desc(),
    ).label("rn")
    subq = select(Message, row_number).where(Message.room_id.in_(room_ids)).subquery()
    latest_msgs_result = await db.execute(select(subq).where(subq.c.rn == 1))
    latest_msgs_rows = latest_msgs_result.fetchall()

    # Map room_id -> latest message data
    latest_by_room: dict = {}
    for row in latest_msgs_rows:
        row_dict = row._asdict()
        room_id = row_dict["room_id"]
        latest_by_room[room_id] = row_dict

    response = []
    for room in rooms:
        last_msg_data = latest_by_room.get(room.id)
        last_msg_resp = None
        if last_msg_data:
            last_msg_resp = MessageResponse(
                id=last_msg_data["id"],
                room_id=last_msg_data["room_id"],
                sender_id=last_msg_data["sender_id"],
                text=last_msg_data["text"],
                image_url=last_msg_data.get("image_url"),
                image_deleted=last_msg_data["image_deleted"],
                created_at=last_msg_data["created_at"],
            )

        last_read_at = room.buyer_last_read_at if room.buyer_id == current_user.id else room.seller_last_read_at
        unread_query = select(func.count(Message.id)).where(
            Message.room_id == room.id,
            Message.sender_id != current_user.id,
        )
        if last_read_at is not None:
            unread_query = unread_query.where(Message.created_at > last_read_at)
        unread_count = (await db.execute(unread_query)).scalar_one()

        response.append(
            ChatRoomResponse(
                id=room.id,
                item_id=room.item_id,
                buyer_id=room.buyer_id,
                seller_id=room.seller_id,
                created_at=room.created_at,
                updated_at=room.updated_at,
                item=room.item,
                last_message=last_msg_resp,
                unread_count=unread_count,
            )
        )
    response.sort(
        key=lambda chat: (
            chat.unread_count > 0,
            chat.last_message.created_at if chat.last_message is not None else chat.updated_at,
        ),
        reverse=True,
    )
    return response


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_room(
    room_id: uuid.UUID,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    room_result = await db.execute(select(ChatRoom).where(ChatRoom.id == room_id))
    room = room_result.scalars().first()
    if not room:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat room not found",
        )

    if room.buyer_id != current_user.id and room.seller_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this chat",
        )

    # Per-user delete: only hide it for the caller. The room (and its
    # messages) is only actually removed once both sides have deleted it.
    now = datetime.now(timezone.utc)
    if room.buyer_id == current_user.id:
        room.buyer_deleted_at = now
    if room.seller_id == current_user.id:
        room.seller_deleted_at = now

    if room.buyer_deleted_at is not None and room.seller_deleted_at is not None:
        await db.delete(room)
    else:
        db.add(room)
    await db.commit()


@router.get("/{room_id}/messages", response_model=list[MessageResponse])
async def get_chat_history(
    room_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Check authorization
    room_result = await db.execute(select(ChatRoom).where(ChatRoom.id == room_id))
    room = room_result.scalars().first()
    if not room:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat room not found",
        )

    if room.buyer_id != current_user.id and room.seller_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this chat history",
        )

    msg_result = await db.execute(
        select(Message).where(Message.room_id == room_id).order_by(Message.created_at.asc()).limit(limit).offset(offset)
    )
    messages = msg_result.scalars().all()
    await _mark_room_read(room, current_user.id, db)
    return messages


async def _mark_room_read(room: ChatRoom, user_id: uuid.UUID, db: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    if room.buyer_id == user_id:
        room.buyer_last_read_at = now
    else:
        room.seller_last_read_at = now
    db.add(room)
    await db.commit()


@router.post("/{room_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_chat_read(
    room_id: uuid.UUID,
    current_user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    room_result = await db.execute(select(ChatRoom).where(ChatRoom.id == room_id))
    room = room_result.scalars().first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat room not found")
    if room.buyer_id != current_user.id and room.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this chat")
    await _mark_room_read(room, current_user.id, db)


@router.websocket("/{room_id}/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    room_id: uuid.UUID,
    token: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        from app.core.security import verify_token

        decoded_token = verify_token(token)
        auth_id = decoded_token.get("uid")
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Check user identity and room permissions
    user_result = await db.execute(select(Profile).where(Profile.auth_id == auth_id))
    user = user_result.scalars().first()
    if not user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    room_result = await db.execute(select(ChatRoom).where(ChatRoom.id == room_id))
    room = room_result.scalars().first()
    if not room or (room.buyer_id != user.id and room.seller_id != user.id):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await manager.connect(websocket, room_id, user.id)

    try:
        while True:
            # Message loop. Body is either plain text (legacy clients), or a JSON
            # object {"text": "...", "image_url": "..."} so a message can carry an
            # attached listing photo alongside its text.
            data = await websocket.receive_text()
            image_url: str | None = None
            try:
                payload = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                payload = None

            if isinstance(payload, dict):
                text = str(payload.get("text") or "").strip()
                image_url = payload.get("image_url")
                if image_url is not None:
                    image_url = str(image_url).strip()[:1024] or None
            else:
                text = data.strip()

            if not text:
                continue

            # Validate message length (must match REST schema: MessageBase.text max_length=5000)
            _WS_MAX_MESSAGE_LENGTH = 5000
            if len(text) > _WS_MAX_MESSAGE_LENGTH:
                await websocket.send_text(
                    json.dumps({"error": f"Message too long. Maximum length is {_WS_MAX_MESSAGE_LENGTH} characters."})
                )
                await websocket.close(code=1009)  # WS 1009 = message too big
                break

            db_message = Message(room_id=room_id, sender_id=user.id, text=text, image_url=image_url)
            db.add(db_message)
            await db.commit()
            await db.refresh(db_message)

            message_data = {
                "id": str(db_message.id),
                "room_id": str(db_message.room_id),
                "sender_id": str(db_message.sender_id),
                "text": db_message.text,
                "image_url": db_message.image_url,
                "image_deleted": db_message.image_deleted,
                "created_at": db_message.created_at.isoformat(),
            }
            await manager.broadcast(message_data, room_id)

    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket, room_id, user.id)
