"""
Database models for Quiz Service
"""
from sqlalchemy import Column, String, Text, DateTime, Integer, Float, JSON
from sqlalchemy.sql import func
import sys
sys.path.append('/app')
from shared.database import Base


class Quiz(Base):
    """Quiz metadata model"""
    __tablename__ = "quizzes"

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    document_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    difficulty = Column(String, default="medium")  # easy, medium, hard
    question_count = Column(Integer, default=0)
    s3_key = Column(String, nullable=True)  # Full quiz data in S3
    status = Column(String, default="pending")  # pending, generated, completed
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Question(Base):
    """Quiz question model"""
    __tablename__ = "questions"

    id = Column(String, primary_key=True)
    quiz_id = Column(String, nullable=False, index=True)
    question_number = Column(Integer, nullable=False)
    question_type = Column(String, nullable=False)  # multiple_choice, true_false, short_answer
    question_text = Column(Text, nullable=False)
    options = Column(JSON, nullable=True)  # JSON array for multiple choice
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=True)
    points = Column(Integer, default=1)


class QuizAttempt(Base):
    """Quiz attempt/submission model"""
    __tablename__ = "quiz_attempts"

    id = Column(String, primary_key=True)
    quiz_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    answers = Column(JSON, nullable=False)  # User's answers
    score = Column(Float, nullable=True)
    max_score = Column(Integer, nullable=True)
    percentage = Column(Float, nullable=True)
    completed_at = Column(DateTime(timezone=True), server_default=func.now())
