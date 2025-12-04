"""
Speech-to-Text (STT) Service
Transcribes audio files to text and stores results in database and S3
"""
import logging
import os
import uuid
from datetime import datetime
from io import BytesIO
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Header, UploadFile, File, BackgroundTasks
from pydantic import BaseModel
import sys
import tempfile

# Add parent directory to path for shared modules
sys.path.append('/app')

from shared.kafka_client import KafkaProducerClient
from shared.s3_client import S3Client
from shared.database import DatabaseManager, get_database_url
from models import Transcription
import speech_recognition as sr

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="STT Service",
    description="Speech-to-Text transcription service",
    version="1.0.0"
)

# Configuration
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092,kafka-2:9093,kafka-3:9094")
S3_BUCKET = os.getenv("STT_S3_BUCKET", "stt-service-storage-dev")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Database configuration
DB_URL = get_database_url(
    user=os.getenv("POSTGRES_USER", "learning_platform"),
    password=os.getenv("POSTGRES_PASSWORD", "password"),
    host=os.getenv("DB_HOST", "postgres"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("STT_DB_NAME", "stt_service_db")
)

# Initialize clients
kafka_producer = KafkaProducerClient(KAFKA_BOOTSTRAP_SERVERS, "stt-service")
s3_client = S3Client(S3_BUCKET, AWS_REGION)
db_manager = DatabaseManager(DB_URL)

# Create tables
db_manager.create_tables()


# Response Models
class TranscriptionResponse(BaseModel):
    transcription_id: str
    status: str
    message: str


class TranscriptionDetail(BaseModel):
    transcription_id: str
    filename: str
    transcription_text: Optional[str]
    language: str
    confidence_score: Optional[float]
    duration_seconds: Optional[float]
    status: str
    created_at: str
    completed_at: Optional[str]


class TranscriptionList(BaseModel):
    count: int
    transcriptions: List[TranscriptionDetail]


@app.get("/health")
async def health_check():
    """Service health check"""
    return {
        "status": "healthy",
        "service": "stt-service",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/stt/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    language: str = "en-US",
    x_user_id: str = Header(None),
    x_username: str = Header(None)
):
    """
    Upload audio file and transcribe to text

    Args:
        file: Audio file (WAV, MP3, FLAC, etc.)
        language: Language code (e.g., 'en-US', 'es-ES')

    Returns:
        Transcription ID and status
    """
    try:
        transcription_id = str(uuid.uuid4())
        timestamp = datetime.utcnow()

        logger.info(f"Starting transcription for user {x_user_id}, id: {transcription_id}")

        # Read file content
        file_content = await file.read()
        file_buffer = BytesIO(file_content)

        # Upload to S3
        s3_key = f"audio/{x_user_id}/{transcription_id}_{file.filename}"
        s3_uri = s3_client.upload_file(
            file_buffer,
            s3_key,
            metadata={
                "user_id": x_user_id or "anonymous",
                "transcription_id": transcription_id,
                "original_filename": file.filename,
                "language": language
            },
            content_type=file.content_type
        )

        # Create database record
        with db_manager.get_session() as session:
            transcription = Transcription(
                id=transcription_id,
                user_id=x_user_id,
                filename=file.filename,
                s3_key=s3_key,
                language=language,
                status="pending"
            )
            session.add(transcription)

        # Process transcription in background
        background_tasks.add_task(
            process_transcription,
            transcription_id,
            file_content,
            language,
            x_user_id
        )

        logger.info(f"Transcription queued: {transcription_id}")

        return TranscriptionResponse(
            transcription_id=transcription_id,
            status="pending",
            message="Transcription queued for processing"
        )

    except Exception as e:
        logger.error(f"Error uploading audio: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to upload audio: {str(e)}")


@app.get("/api/stt/transcription/{transcription_id}", response_model=TranscriptionDetail)
async def get_transcription(
    transcription_id: str,
    x_user_id: str = Header(None)
):
    """
    Get transcription result

    Args:
        transcription_id: Transcription identifier

    Returns:
        Transcription details and text
    """
    with db_manager.get_session() as session:
        transcription = session.query(Transcription).filter(
            Transcription.id == transcription_id
        ).first()

        if not transcription:
            raise HTTPException(status_code=404, detail="Transcription not found")

        # Verify user ownership
        if transcription.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        return TranscriptionDetail(
            transcription_id=transcription.id,
            filename=transcription.filename,
            transcription_text=transcription.transcription_text,
            language=transcription.language,
            confidence_score=transcription.confidence_score,
            duration_seconds=transcription.duration_seconds,
            status=transcription.status,
            created_at=transcription.created_at.isoformat(),
            completed_at=transcription.completed_at.isoformat() if transcription.completed_at else None
        )


@app.get("/api/stt/transcriptions", response_model=TranscriptionList)
async def list_transcriptions(
    x_user_id: str = Header(None),
    limit: int = 10,
    offset: int = 0
):
    """
    List user's transcriptions

    Args:
        limit: Maximum number of results
        offset: Offset for pagination

    Returns:
        List of transcriptions
    """
    with db_manager.get_session() as session:
        transcriptions = session.query(Transcription).filter(
            Transcription.user_id == x_user_id
        ).order_by(Transcription.created_at.desc()).limit(limit).offset(offset).all()

        return TranscriptionList(
            count=len(transcriptions),
            transcriptions=[
                TranscriptionDetail(
                    transcription_id=t.id,
                    filename=t.filename,
                    transcription_text=t.transcription_text,
                    language=t.language,
                    confidence_score=t.confidence_score,
                    duration_seconds=t.duration_seconds,
                    status=t.status,
                    created_at=t.created_at.isoformat(),
                    completed_at=t.completed_at.isoformat() if t.completed_at else None
                )
                for t in transcriptions
            ]
        )


@app.delete("/api/stt/transcription/{transcription_id}")
async def delete_transcription(
    transcription_id: str,
    x_user_id: str = Header(None)
):
    """
    Delete transcription and associated audio file

    Args:
        transcription_id: Transcription identifier
    """
    with db_manager.get_session() as session:
        transcription = session.query(Transcription).filter(
            Transcription.id == transcription_id
        ).first()

        if not transcription:
            raise HTTPException(status_code=404, detail="Transcription not found")

        # Verify user ownership
        if transcription.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        try:
            # Delete from S3
            s3_client.delete_file(transcription.s3_key)

            # Delete from database
            session.delete(transcription)

            logger.info(f"Transcription deleted: {transcription_id}")

            return {"message": "Transcription deleted successfully", "transcription_id": transcription_id}

        except Exception as e:
            logger.error(f"Error deleting transcription: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to delete transcription: {str(e)}")


def process_transcription(transcription_id: str, audio_data: bytes, language: str, user_id: str):
    """Process audio transcription in background"""
    try:
        # Update status to processing
        with db_manager.get_session() as session:
            transcription = session.query(Transcription).filter(
                Transcription.id == transcription_id
            ).first()
            transcription.status = "processing"
            session.commit()

        # Save audio to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_audio:
            temp_audio.write(audio_data)
            temp_audio_path = temp_audio.name

        # Perform transcription using speech_recognition
        recognizer = sr.Recognizer()

        with sr.AudioFile(temp_audio_path) as source:
            audio = recognizer.record(source)
            duration = len(audio_data) / 16000.0  # Approximate duration

            # Use Google Speech Recognition (free)
            text = recognizer.recognize_google(audio, language=language)
            confidence = 0.85  # Google doesn't provide confidence, use approximate

        # Clean up temp file
        os.unlink(temp_audio_path)

        # Update database with results
        with db_manager.get_session() as session:
            transcription = session.query(Transcription).filter(
                Transcription.id == transcription_id
            ).first()
            transcription.transcription_text = text
            transcription.confidence_score = confidence
            transcription.duration_seconds = duration
            transcription.status = "completed"
            transcription.completed_at = datetime.utcnow()
            session.commit()

        # Publish Kafka event
        kafka_producer.produce_event(
            topic="audio.transcription.completed",
            event_type="audio.transcription.completed",
            payload={
                "transcription_id": transcription_id,
                "transcription_text": text,
                "confidence_score": confidence,
                "language": language
            },
            user_id=user_id,
            key=transcription_id
        )
        kafka_producer.flush()

        logger.info(f"Transcription completed: {transcription_id}")

    except Exception as e:
        logger.error(f"Error processing transcription {transcription_id}: {str(e)}")

        # Update status to failed
        with db_manager.get_session() as session:
            transcription = session.query(Transcription).filter(
                Transcription.id == transcription_id
            ).first()
            transcription.status = "failed"
            session.commit()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
