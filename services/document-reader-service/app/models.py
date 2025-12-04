"""
Database models for Document Reader Service
"""
from sqlalchemy import Column, String, Text, DateTime, Integer, Float
from sqlalchemy.sql import func
import sys
sys.path.append('/app')
from shared.database import Base


class Document(Base):
    """Document metadata model"""
    __tablename__ = "documents"

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    filename = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # pdf, docx, txt
    s3_key = Column(String, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    page_count = Column(Integer, nullable=True)
    status = Column(String, default="pending")  # pending, processing, completed, failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    processed_at = Column(DateTime(timezone=True), nullable=True)


class Note(Base):
    """Generated notes model"""
    __tablename__ = "notes"

    id = Column(String, primary_key=True)
    document_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    title = Column(String, nullable=True)
    summary = Column(Text, nullable=True)
    key_points = Column(Text, nullable=True)  # JSON array of key points
    full_notes = Column(Text, nullable=True)
    s3_key = Column(String, nullable=True)  # S3 key for detailed notes
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
