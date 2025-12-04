"""
Database models for STT Service
"""
from sqlalchemy import Column, String, Text, DateTime, Float, Integer
from sqlalchemy.sql import func
import sys
sys.path.append('/app')
from shared.database import Base


class Transcription(Base):
    """Transcription metadata model"""
    __tablename__ = "transcriptions"

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    filename = Column(String, nullable=False)
    s3_key = Column(String, nullable=False)
    transcription_text = Column(Text, nullable=True)
    language = Column(String, default="en")
    confidence_score = Column(Float, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    status = Column(String, default="pending")  # pending, processing, completed, failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
