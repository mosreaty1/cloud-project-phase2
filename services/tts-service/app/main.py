"""
Text-to-Speech (TTS) Service
Converts text input to natural-sounding speech and stores audio files in S3
"""
import logging
import os
import uuid
from datetime import datetime
from io import BytesIO
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, BackgroundTasks
from pydantic import BaseModel
import sys

# Add parent directory to path for shared modules
sys.path.append('/app')

from shared.kafka_client import KafkaProducerClient
from shared.s3_client import S3Client
from gtts import gTTS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="TTS Service",
    description="Text-to-Speech conversion service",
    version="1.0.0"
)

# Configuration
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092,kafka-2:9093,kafka-3:9094")
S3_BUCKET = os.getenv("TTS_S3_BUCKET", "tts-service-storage-dev")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Initialize clients
kafka_producer = KafkaProducerClient(KAFKA_BOOTSTRAP_SERVERS, "tts-service")
s3_client = S3Client(S3_BUCKET, AWS_REGION)


# Request/Response Models
class SynthesizeRequest(BaseModel):
    text: str
    language: str = "en"
    slow: bool = False
    voice: Optional[str] = None  # Future: support multiple voices


class SynthesizeResponse(BaseModel):
    audio_id: str
    status: str
    s3_key: str
    s3_uri: str
    download_url: str
    created_at: str


class AudioInfo(BaseModel):
    audio_id: str
    s3_key: str
    s3_uri: str
    download_url: str
    created_at: str
    metadata: dict


# In-memory storage for audio metadata (replace with Redis/database in production)
audio_metadata_store = {}


@app.get("/health")
async def health_check():
    """Service health check"""
    return {
        "status": "healthy",
        "service": "tts-service",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/tts/synthesize", response_model=SynthesizeResponse)
async def synthesize_speech(
    request: SynthesizeRequest,
    background_tasks: BackgroundTasks,
    x_user_id: str = Header(None),
    x_username: str = Header(None)
):
    """
    Generate speech from text

    Args:
        text: Text to convert to speech
        language: Language code (e.g., 'en', 'es', 'fr')
        slow: Whether to use slow speech

    Returns:
        Audio ID and S3 location
    """
    try:
        audio_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().isoformat()

        logger.info(f"Synthesizing speech for user {x_user_id}, audio_id: {audio_id}")

        # Generate speech using gTTS
        tts = gTTS(text=request.text, lang=request.language, slow=request.slow)

        # Save to BytesIO buffer
        audio_buffer = BytesIO()
        tts.write_to_fp(audio_buffer)
        audio_buffer.seek(0)

        # Upload to S3
        s3_key = f"audio/{x_user_id}/{audio_id}.mp3"
        s3_uri = s3_client.upload_file(
            audio_buffer,
            s3_key,
            metadata={
                "user_id": x_user_id or "anonymous",
                "audio_id": audio_id,
                "language": request.language,
                "text_length": str(len(request.text)),
                "created_at": timestamp
            },
            content_type="audio/mpeg"
        )

        # Generate presigned URL for download
        download_url = s3_client.generate_presigned_url(s3_key, expiration=3600)

        # Store metadata
        audio_metadata_store[audio_id] = {
            "audio_id": audio_id,
            "user_id": x_user_id,
            "s3_key": s3_key,
            "s3_uri": s3_uri,
            "language": request.language,
            "text": request.text[:100],  # Store first 100 chars
            "created_at": timestamp
        }

        # Publish Kafka event in background
        background_tasks.add_task(
            publish_audio_generated_event,
            audio_id,
            s3_key,
            x_user_id
        )

        logger.info(f"Audio generated successfully: {audio_id}")

        return SynthesizeResponse(
            audio_id=audio_id,
            status="completed",
            s3_key=s3_key,
            s3_uri=s3_uri,
            download_url=download_url,
            created_at=timestamp
        )

    except Exception as e:
        logger.error(f"Error synthesizing speech: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate speech: {str(e)}")


@app.get("/api/tts/audio/{audio_id}", response_model=AudioInfo)
async def get_audio(
    audio_id: str,
    x_user_id: str = Header(None)
):
    """
    Retrieve audio file information

    Args:
        audio_id: Audio identifier

    Returns:
        Audio metadata and download URL
    """
    if audio_id not in audio_metadata_store:
        raise HTTPException(status_code=404, detail="Audio not found")

    metadata = audio_metadata_store[audio_id]

    # Verify user ownership (in production, check against database)
    if metadata["user_id"] != x_user_id and x_user_id != "admin":
        raise HTTPException(status_code=403, detail="Access denied")

    # Generate fresh presigned URL
    download_url = s3_client.generate_presigned_url(metadata["s3_key"], expiration=3600)

    return AudioInfo(
        audio_id=audio_id,
        s3_key=metadata["s3_key"],
        s3_uri=metadata["s3_uri"],
        download_url=download_url,
        created_at=metadata["created_at"],
        metadata={
            "language": metadata["language"],
            "text_preview": metadata["text"]
        }
    )


@app.delete("/api/tts/audio/{audio_id}")
async def delete_audio(
    audio_id: str,
    x_user_id: str = Header(None)
):
    """
    Delete audio file

    Args:
        audio_id: Audio identifier
    """
    if audio_id not in audio_metadata_store:
        raise HTTPException(status_code=404, detail="Audio not found")

    metadata = audio_metadata_store[audio_id]

    # Verify user ownership
    if metadata["user_id"] != x_user_id and x_user_id != "admin":
        raise HTTPException(status_code=403, detail="Access denied")

    try:
        # Delete from S3
        s3_client.delete_file(metadata["s3_key"])

        # Remove from metadata store
        del audio_metadata_store[audio_id]

        logger.info(f"Audio deleted: {audio_id}")

        return {"message": "Audio deleted successfully", "audio_id": audio_id}

    except Exception as e:
        logger.error(f"Error deleting audio: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to delete audio: {str(e)}")


@app.get("/api/tts/audio")
async def list_audio(
    x_user_id: str = Header(None),
    limit: int = 10
):
    """
    List user's audio files

    Args:
        limit: Maximum number of results

    Returns:
        List of audio metadata
    """
    user_audio = [
        metadata for metadata in audio_metadata_store.values()
        if metadata["user_id"] == x_user_id
    ]

    # Sort by created_at descending
    user_audio.sort(key=lambda x: x["created_at"], reverse=True)

    return {
        "count": len(user_audio),
        "audio_files": user_audio[:limit]
    }


def publish_audio_generated_event(audio_id: str, s3_key: str, user_id: str):
    """Publish audio generation completed event to Kafka"""
    try:
        kafka_producer.produce_event(
            topic="audio.generation.completed",
            event_type="audio.generation.completed",
            payload={
                "audio_id": audio_id,
                "s3_key": s3_key,
                "format": "mp3"
            },
            user_id=user_id,
            key=audio_id
        )
        kafka_producer.flush()
        logger.info(f"Published audio.generation.completed event for {audio_id}")
    except Exception as e:
        logger.error(f"Failed to publish Kafka event: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
