"""
Quiz and Exercise Service
Generates quizzes from documents and manages quiz attempts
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
import threading

# Add parent directory to path for shared modules
sys.path.append('/app')

from shared.kafka_client import KafkaProducerClient, KafkaConsumerClient
from shared.s3_client import S3Client
from shared.database import DatabaseManager, get_database_url
from models import Quiz, Question, QuizAttempt

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Quiz Service",
    description="Quiz generation and management service",
    version="1.0.0"
)

# Configuration
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092,kafka-2:9093,kafka-3:9094")
S3_BUCKET = os.getenv("QUIZ_S3_BUCKET", "quiz-service-storage-dev")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Database configuration
DB_URL = get_database_url(
    user=os.getenv("POSTGRES_USER", "learning_platform"),
    password=os.getenv("POSTGRES_PASSWORD", "password"),
    host=os.getenv("DB_HOST", "postgres"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("QUIZ_DB_NAME", "quiz_service_db")
)

# Initialize clients
kafka_producer = KafkaProducerClient(KAFKA_BOOTSTRAP_SERVERS, "quiz-service")
s3_client = S3Client(S3_BUCKET, AWS_REGION)
db_manager = DatabaseManager(DB_URL)

# Create tables
db_manager.create_tables()


# Request/Response Models
class GenerateQuizRequest(BaseModel):
    document_id: str
    question_count: int = 10
    difficulty: str = "medium"


class QuizResponse(BaseModel):
    quiz_id: str
    title: str
    description: Optional[str]
    question_count: int
    difficulty: str
    status: str
    created_at: str


class QuestionResponse(BaseModel):
    question_id: str
    question_number: int
    question_type: str
    question_text: str
    options: Optional[List[str]]
    points: int


class QuizDetail(BaseModel):
    quiz_id: str
    title: str
    description: Optional[str]
    difficulty: str
    questions: List[QuestionResponse]


class SubmitAnswerRequest(BaseModel):
    question_id: str
    answer: str


class SubmitQuizRequest(BaseModel):
    answers: dict  # {question_id: answer}


class QuizResultResponse(BaseModel):
    attempt_id: str
    quiz_id: str
    score: float
    max_score: int
    percentage: float
    correct_answers: int
    total_questions: int
    detailed_results: List[dict]


@app.get("/health")
async def health_check():
    """Service health check"""
    return {
        "status": "healthy",
        "service": "quiz-service",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/quiz/generate", response_model=QuizResponse)
async def generate_quiz(
    request: GenerateQuizRequest,
    background_tasks: BackgroundTasks,
    x_user_id: str = Header(None),
    x_username: str = Header(None)
):
    """
    Generate a quiz from a document

    Args:
        document_id: ID of the document to create quiz from
        question_count: Number of questions to generate
        difficulty: Difficulty level (easy, medium, hard)

    Returns:
        Quiz metadata
    """
    try:
        quiz_id = str(uuid.uuid4())
        timestamp = datetime.utcnow()

        logger.info(f"Generating quiz for document {request.document_id}, user {x_user_id}")

        # Create quiz record
        with db_manager.get_session() as session:
            quiz = Quiz(
                id=quiz_id,
                user_id=x_user_id,
                document_id=request.document_id,
                title=f"Quiz for Document {request.document_id[:8]}",
                description="Auto-generated quiz from document content",
                difficulty=request.difficulty,
                question_count=request.question_count,
                status="pending"
            )
            session.add(quiz)

        # Publish quiz request event
        kafka_producer.produce_event(
            topic="quiz.requested",
            event_type="quiz.requested",
            payload={
                "quiz_id": quiz_id,
                "document_id": request.document_id,
                "question_count": request.question_count,
                "difficulty": request.difficulty
            },
            user_id=x_user_id,
            key=quiz_id
        )
        kafka_producer.flush()

        # Generate quiz in background (mock implementation)
        background_tasks.add_task(
            generate_quiz_questions,
            quiz_id,
            request.document_id,
            request.question_count,
            request.difficulty,
            x_user_id
        )

        logger.info(f"Quiz generation queued: {quiz_id}")

        return QuizResponse(
            quiz_id=quiz_id,
            title=f"Quiz for Document {request.document_id[:8]}",
            description="Auto-generated quiz from document content",
            question_count=request.question_count,
            difficulty=request.difficulty,
            status="pending",
            created_at=timestamp.isoformat()
        )

    except Exception as e:
        logger.error(f"Error generating quiz: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate quiz: {str(e)}")


@app.get("/api/quiz/{quiz_id}", response_model=QuizDetail)
async def get_quiz(
    quiz_id: str,
    x_user_id: str = Header(None)
):
    """Get quiz questions (without answers)"""
    with db_manager.get_session() as session:
        quiz = session.query(Quiz).filter(Quiz.id == quiz_id).first()

        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")

        if quiz.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        questions = session.query(Question).filter(
            Question.quiz_id == quiz_id
        ).order_by(Question.question_number).all()

        return QuizDetail(
            quiz_id=quiz.id,
            title=quiz.title,
            description=quiz.description,
            difficulty=quiz.difficulty,
            questions=[
                QuestionResponse(
                    question_id=q.id,
                    question_number=q.question_number,
                    question_type=q.question_type,
                    question_text=q.question_text,
                    options=q.options,
                    points=q.points
                )
                for q in questions
            ]
        )


@app.post("/api/quiz/{quiz_id}/submit", response_model=QuizResultResponse)
async def submit_quiz(
    quiz_id: str,
    request: SubmitQuizRequest,
    x_user_id: str = Header(None)
):
    """
    Submit quiz answers and get results

    Args:
        quiz_id: Quiz identifier
        answers: Dictionary of question_id to answer

    Returns:
        Quiz results with score and feedback
    """
    try:
        with db_manager.get_session() as session:
            quiz = session.query(Quiz).filter(Quiz.id == quiz_id).first()

            if not quiz:
                raise HTTPException(status_code=404, detail="Quiz not found")

            questions = session.query(Question).filter(
                Question.quiz_id == quiz_id
            ).all()

            # Calculate score
            total_score = 0
            max_score = sum(q.points for q in questions)
            correct_count = 0
            detailed_results = []

            for question in questions:
                user_answer = request.answers.get(question.id, "").strip().lower()
                correct_answer = question.correct_answer.strip().lower()

                is_correct = user_answer == correct_answer
                if is_correct:
                    total_score += question.points
                    correct_count += 1

                detailed_results.append({
                    "question_id": question.id,
                    "question_text": question.question_text,
                    "user_answer": request.answers.get(question.id, ""),
                    "correct_answer": question.correct_answer,
                    "is_correct": is_correct,
                    "points_earned": question.points if is_correct else 0,
                    "explanation": question.explanation
                })

            percentage = (total_score / max_score * 100) if max_score > 0 else 0

            # Save attempt
            attempt_id = str(uuid.uuid4())
            attempt = QuizAttempt(
                id=attempt_id,
                quiz_id=quiz_id,
                user_id=x_user_id,
                answers=request.answers,
                score=total_score,
                max_score=max_score,
                percentage=percentage
            )
            session.add(attempt)

            logger.info(f"Quiz submitted: {quiz_id}, score: {total_score}/{max_score}")

            return QuizResultResponse(
                attempt_id=attempt_id,
                quiz_id=quiz_id,
                score=total_score,
                max_score=max_score,
                percentage=percentage,
                correct_answers=correct_count,
                total_questions=len(questions),
                detailed_results=detailed_results
            )

    except Exception as e:
        logger.error(f"Error submitting quiz: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to submit quiz: {str(e)}")


@app.get("/api/quiz/{quiz_id}/results")
async def get_quiz_results(
    quiz_id: str,
    x_user_id: str = Header(None)
):
    """Get user's quiz attempts and results"""
    with db_manager.get_session() as session:
        attempts = session.query(QuizAttempt).filter(
            QuizAttempt.quiz_id == quiz_id,
            QuizAttempt.user_id == x_user_id
        ).order_by(QuizAttempt.completed_at.desc()).all()

        return {
            "quiz_id": quiz_id,
            "attempt_count": len(attempts),
            "attempts": [
                {
                    "attempt_id": a.id,
                    "score": a.score,
                    "max_score": a.max_score,
                    "percentage": a.percentage,
                    "completed_at": a.completed_at.isoformat()
                }
                for a in attempts
            ]
        }


@app.get("/api/quiz/history")
async def get_quiz_history(
    x_user_id: str = Header(None),
    limit: int = 10
):
    """Get user's quiz history"""
    with db_manager.get_session() as session:
        quizzes = session.query(Quiz).filter(
            Quiz.user_id == x_user_id
        ).order_by(Quiz.created_at.desc()).limit(limit).all()

        return {
            "count": len(quizzes),
            "quizzes": [
                {
                    "quiz_id": q.id,
                    "title": q.title,
                    "difficulty": q.difficulty,
                    "question_count": q.question_count,
                    "status": q.status,
                    "created_at": q.created_at.isoformat()
                }
                for q in quizzes
            ]
        }


@app.delete("/api/quiz/{quiz_id}")
async def delete_quiz(
    quiz_id: str,
    x_user_id: str = Header(None)
):
    """Delete a quiz"""
    with db_manager.get_session() as session:
        quiz = session.query(Quiz).filter(Quiz.id == quiz_id).first()

        if not quiz:
            raise HTTPException(status_code=404, detail="Quiz not found")

        if quiz.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        # Delete questions
        session.query(Question).filter(Question.quiz_id == quiz_id).delete()

        # Delete attempts
        session.query(QuizAttempt).filter(QuizAttempt.quiz_id == quiz_id).delete()

        # Delete quiz
        session.delete(quiz)

        logger.info(f"Quiz deleted: {quiz_id}")

        return {"message": "Quiz deleted successfully", "quiz_id": quiz_id}


def generate_quiz_questions(quiz_id: str, document_id: str, question_count: int, difficulty: str, user_id: str):
    """Generate quiz questions (mock implementation)"""
    try:
        logger.info(f"Generating questions for quiz: {quiz_id}")

        # Mock question generation
        mock_questions = [
            {
                "type": "multiple_choice",
                "text": f"Question {i+1}: What is the main topic of this document?",
                "options": ["Option A", "Option B", "Option C", "Option D"],
                "correct": "Option A",
                "explanation": "This is the correct answer because..."
            }
            for i in range(question_count)
        ]

        # Save questions to database
        with db_manager.get_session() as session:
            for i, q_data in enumerate(mock_questions):
                question = Question(
                    id=str(uuid.uuid4()),
                    quiz_id=quiz_id,
                    question_number=i + 1,
                    question_type=q_data["type"],
                    question_text=q_data["text"],
                    options=q_data.get("options"),
                    correct_answer=q_data["correct"],
                    explanation=q_data.get("explanation"),
                    points=1
                )
                session.add(question)

            # Update quiz status
            quiz = session.query(Quiz).filter(Quiz.id == quiz_id).first()
            quiz.status = "generated"

        # Publish event
        kafka_producer.produce_event(
            topic="quiz.generated",
            event_type="quiz.generated",
            payload={
                "quiz_id": quiz_id,
                "document_id": document_id,
                "question_count": question_count,
                "difficulty": difficulty
            },
            user_id=user_id,
            key=quiz_id
        )
        kafka_producer.flush()

        logger.info(f"Quiz generated: {quiz_id}")

    except Exception as e:
        logger.error(f"Error generating quiz questions: {str(e)}")


# Kafka consumer for document.processed events
def start_kafka_consumer():
    """Start Kafka consumer in background thread"""
    def consume_events():
        consumer = KafkaConsumerClient(
            KAFKA_BOOTSTRAP_SERVERS,
            "quiz-service-consumer-group",
            ["document.processed", "notes.generated"]
        )

        def handle_event(event: dict):
            logger.info(f"Received event: {event['event_type']}")
            # Handle document.processed events
            # In production, this would trigger automatic quiz generation

        consumer.consume_messages(handle_event)

    # Start consumer in background thread
    consumer_thread = threading.Thread(target=consume_events, daemon=True)
    consumer_thread.start()
    logger.info("Kafka consumer started")


# Start consumer on startup
@app.on_event("startup")
async def startup_event():
    """Start background tasks on application startup"""
    # Uncomment to enable Kafka consumer
    # start_kafka_consumer()
    logger.info("Quiz service started")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8005)
