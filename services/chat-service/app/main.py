"""
Chat Completion Service
Provides conversational AI capabilities with context management
"""
import logging
import os
import uuid
import json
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Header, BackgroundTasks
from pydantic import BaseModel
import sys

# Add parent directory to path for shared modules
sys.path.append('/app')

from shared.kafka_client import KafkaProducerClient
from shared.s3_client import S3Client
from shared.database import DatabaseManager, get_database_url
from models import Conversation, Message

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Chat Service",
    description="Conversational AI service with context management",
    version="1.0.0"
)

# Configuration
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092,kafka-2:9093,kafka-3:9094")
S3_BUCKET = os.getenv("CHAT_S3_BUCKET", "chat-service-storage-dev")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Database configuration
DB_URL = get_database_url(
    user=os.getenv("POSTGRES_USER", "learning_platform"),
    password=os.getenv("POSTGRES_PASSWORD", "password"),
    host=os.getenv("DB_HOST", "postgres"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("CHAT_DB_NAME", "chat_service_db")
)

# Initialize clients
kafka_producer = KafkaProducerClient(KAFKA_BOOTSTRAP_SERVERS, "chat-service")
s3_client = S3Client(S3_BUCKET, AWS_REGION)
db_manager = DatabaseManager(DB_URL)

# Create tables
db_manager.create_tables()

# Mock AI client (replace with actual OpenAI in production)
class MockAIClient:
    """Mock AI client for demonstration"""
    def chat_completion(self, messages: List[dict]) -> str:
        # Simple mock response
        user_message = messages[-1]["content"] if messages else ""
        return f"This is a mock AI response to: '{user_message}'. In production, this would use OpenAI or similar AI service."

ai_client = MockAIClient()


# Request/Response Models
class ChatMessageRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None


class ChatMessageResponse(BaseModel):
    conversation_id: str
    message_id: str
    role: str
    content: str
    created_at: str


class ConversationDetail(BaseModel):
    conversation_id: str
    title: Optional[str]
    message_count: int
    created_at: str
    updated_at: Optional[str]


class ConversationHistory(BaseModel):
    conversation_id: str
    title: Optional[str]
    messages: List[dict]


@app.get("/health")
async def health_check():
    """Service health check"""
    return {
        "status": "healthy",
        "service": "chat-service",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/chat/message", response_model=ChatMessageResponse)
async def send_message(
    request: ChatMessageRequest,
    background_tasks: BackgroundTasks,
    x_user_id: str = Header(None),
    x_username: str = Header(None)
):
    """
    Send a message and get AI response

    Args:
        message: User message
        conversation_id: Optional conversation ID (creates new if not provided)

    Returns:
        AI response message
    """
    try:
        conversation_id = request.conversation_id
        timestamp = datetime.utcnow()

        # Create or get conversation
        with db_manager.get_session() as session:
            if not conversation_id:
                # Create new conversation
                conversation_id = str(uuid.uuid4())
                conversation = Conversation(
                    id=conversation_id,
                    user_id=x_user_id,
                    title=request.message[:50],  # Use first 50 chars as title
                    message_count=0
                )
                session.add(conversation)
                logger.info(f"Created new conversation: {conversation_id}")
            else:
                # Get existing conversation
                conversation = session.query(Conversation).filter(
                    Conversation.id == conversation_id
                ).first()

                if not conversation:
                    raise HTTPException(status_code=404, detail="Conversation not found")

                if conversation.user_id != x_user_id:
                    raise HTTPException(status_code=403, detail="Access denied")

            # Save user message
            user_message_id = str(uuid.uuid4())
            user_message = Message(
                id=user_message_id,
                conversation_id=conversation_id,
                user_id=x_user_id,
                role="user",
                content=request.message
            )
            session.add(user_message)

            # Get conversation history for context
            history_messages = session.query(Message).filter(
                Message.conversation_id == conversation_id
            ).order_by(Message.created_at.asc()).all()

            # Build context for AI
            context = [
                {"role": msg.role, "content": msg.content}
                for msg in history_messages
            ]
            context.append({"role": "user", "content": request.message})

            # Get AI response
            ai_response = ai_client.chat_completion(context)

            # Save AI message
            assistant_message_id = str(uuid.uuid4())
            assistant_message = Message(
                id=assistant_message_id,
                conversation_id=conversation_id,
                user_id=x_user_id,
                role="assistant",
                content=ai_response
            )
            session.add(assistant_message)

            # Update conversation
            conversation.message_count = len(history_messages) + 2
            conversation.updated_at = timestamp

            session.commit()

        # Publish event in background
        background_tasks.add_task(
            publish_chat_event,
            conversation_id,
            user_message_id,
            assistant_message_id,
            x_user_id
        )

        logger.info(f"Chat message processed: {conversation_id}")

        return ChatMessageResponse(
            conversation_id=conversation_id,
            message_id=assistant_message_id,
            role="assistant",
            content=ai_response,
            created_at=timestamp.isoformat()
        )

    except Exception as e:
        logger.error(f"Error processing chat message: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process message: {str(e)}")


@app.get("/api/chat/conversations")
async def list_conversations(
    x_user_id: str = Header(None),
    limit: int = 10,
    offset: int = 0
):
    """
    List user's conversations

    Args:
        limit: Maximum number of results
        offset: Offset for pagination

    Returns:
        List of conversations
    """
    with db_manager.get_session() as session:
        conversations = session.query(Conversation).filter(
            Conversation.user_id == x_user_id
        ).order_by(Conversation.updated_at.desc()).limit(limit).offset(offset).all()

        return {
            "count": len(conversations),
            "conversations": [
                {
                    "conversation_id": c.id,
                    "title": c.title,
                    "message_count": c.message_count,
                    "created_at": c.created_at.isoformat(),
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None
                }
                for c in conversations
            ]
        }


@app.get("/api/chat/conversations/{conversation_id}", response_model=ConversationHistory)
async def get_conversation_history(
    conversation_id: str,
    x_user_id: str = Header(None)
):
    """
    Get conversation history

    Args:
        conversation_id: Conversation identifier

    Returns:
        Complete conversation history
    """
    with db_manager.get_session() as session:
        conversation = session.query(Conversation).filter(
            Conversation.id == conversation_id
        ).first()

        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

        if conversation.user_id != x_user_id:
            raise HTTPException(status_code=403, detail="Access denied")

        messages = session.query(Message).filter(
            Message.conversation_id == conversation_id
        ).order_by(Message.created_at.asc()).all()

        return ConversationHistory(
            conversation_id=conversation.id,
            title=conversation.title,
            messages=[
                {
                    "message_id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "created_at": m.created_at.isoformat()
                }
                for m in messages
            ]
        )


@app.delete("/api/chat/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    background_tasks: BackgroundTasks,
    x_user_id: str = Header(None)
):
    """
    Delete conversation and all messages

    Args:
        conversation_id: Conversation identifier
    """
    with db_manager.get_session() as session:
        conversation = session.query(Conversation).filter(
            Conversation.id == conversation_id
        ).first()

        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

        if conversation.user_id != x_user_id:
            raise HTTPException(status_code=403, detail="Access denied")

        # Delete all messages
        session.query(Message).filter(
            Message.conversation_id == conversation_id
        ).delete()

        # Delete conversation
        session.delete(conversation)

        # Archive to S3 in background
        background_tasks.add_task(archive_conversation, conversation_id, x_user_id)

        logger.info(f"Conversation deleted: {conversation_id}")

        return {"message": "Conversation deleted successfully", "conversation_id": conversation_id}


def publish_chat_event(conversation_id: str, user_message_id: str, assistant_message_id: str, user_id: str):
    """Publish chat message event to Kafka"""
    try:
        kafka_producer.produce_event(
            topic="chat.message",
            event_type="chat.message",
            payload={
                "conversation_id": conversation_id,
                "user_message_id": user_message_id,
                "assistant_message_id": assistant_message_id
            },
            user_id=user_id,
            key=conversation_id
        )
        kafka_producer.flush()
        logger.info(f"Published chat.message event for conversation {conversation_id}")
    except Exception as e:
        logger.error(f"Failed to publish Kafka event: {str(e)}")


def archive_conversation(conversation_id: str, user_id: str):
    """Archive deleted conversation to S3"""
    try:
        # Get conversation data from database before deletion
        with db_manager.get_session() as session:
            messages = session.query(Message).filter(
                Message.conversation_id == conversation_id
            ).all()

            archive_data = {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "archived_at": datetime.utcnow().isoformat(),
                "messages": [
                    {
                        "role": m.role,
                        "content": m.content,
                        "created_at": m.created_at.isoformat()
                    }
                    for m in messages
                ]
            }

            # Upload to S3
            s3_key = f"archives/{user_id}/{conversation_id}.json"
            archive_json = json.dumps(archive_data, indent=2).encode('utf-8')
            from io import BytesIO
            s3_client.upload_file(
                BytesIO(archive_json),
                s3_key,
                content_type="application/json"
            )

            logger.info(f"Conversation archived: {conversation_id}")

    except Exception as e:
        logger.error(f"Failed to archive conversation: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)
