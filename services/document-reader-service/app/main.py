"""
Document Reader Service
Processes documents (PDF, DOCX, TXT) and generates AI-powered notes
"""
import logging
import os
import uuid
import json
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
from models import Document, Note

# Document processing libraries
import PyPDF2
from docx import Document as DocxDocument

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Document Reader Service",
    description="Document processing and note generation service",
    version="1.0.0"
)

# Configuration
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-1:9092,kafka-2:9093,kafka-3:9094")
S3_BUCKET = os.getenv("DOCUMENT_S3_BUCKET", "document-reader-storage-dev")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Database configuration
DB_URL = get_database_url(
    user=os.getenv("POSTGRES_USER", "learning_platform"),
    password=os.getenv("POSTGRES_PASSWORD", "password"),
    host=os.getenv("DB_HOST", "postgres"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DOCUMENT_DB_NAME", "document_reader_db")
)

# Initialize clients
kafka_producer = KafkaProducerClient(KAFKA_BOOTSTRAP_SERVERS, "document-reader-service")
s3_client = S3Client(S3_BUCKET, AWS_REGION)
db_manager = DatabaseManager(DB_URL)

# Create tables
db_manager.create_tables()

# Supported file types
SUPPORTED_EXTENSIONS = ['.pdf', '.docx', '.txt']


# Response Models
class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    message: str


class DocumentDetail(BaseModel):
    document_id: str
    filename: str
    file_type: str
    file_size_bytes: int
    page_count: Optional[int]
    status: str
    created_at: str
    processed_at: Optional[str]


class NoteDetail(BaseModel):
    note_id: str
    document_id: str
    title: Optional[str]
    summary: Optional[str]
    key_points: List[str]
    created_at: str


@app.get("/health")
async def health_check():
    """Service health check"""
    return {
        "status": "healthy",
        "service": "document-reader-service",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.post("/api/documents/upload", response_model=DocumentUploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    x_user_id: str = Header(None),
    x_username: str = Header(None)
):
    """
    Upload a document for processing

    Args:
        file: Document file (PDF, DOCX, TXT)

    Returns:
        Document ID and status
    """
    try:
        # Validate file type
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type. Supported: {', '.join(SUPPORTED_EXTENSIONS)}"
            )

        document_id = str(uuid.uuid4())
        timestamp = datetime.utcnow()

        logger.info(f"Uploading document for user {x_user_id}, id: {document_id}")

        # Read file content
        file_content = await file.read()
        file_size = len(file_content)
        file_buffer = BytesIO(file_content)

        # Upload to S3
        s3_key = f"documents/{x_user_id}/{document_id}_{file.filename}"
        s3_uri = s3_client.upload_file(
            file_buffer,
            s3_key,
            metadata={
                "user_id": x_user_id or "anonymous",
                "document_id": document_id,
                "original_filename": file.filename,
                "file_type": file_ext[1:]  # Remove dot
            },
            content_type=file.content_type
        )

        # Create database record
        with db_manager.get_session() as session:
            document = Document(
                id=document_id,
                user_id=x_user_id,
                filename=file.filename,
                file_type=file_ext[1:],
                s3_key=s3_key,
                file_size_bytes=file_size,
                status="pending"
            )
            session.add(document)

        # Publish upload event
        kafka_producer.produce_event(
            topic="document.uploaded",
            event_type="document.uploaded",
            payload={
                "document_id": document_id,
                "filename": file.filename,
                "file_type": file_ext[1:],
                "s3_key": s3_key
            },
            user_id=x_user_id,
            key=document_id
        )
        kafka_producer.flush()

        # Process document in background
        background_tasks.add_task(
            process_document,
            document_id,
            file_content,
            file_ext[1:],
            x_user_id
        )

        logger.info(f"Document uploaded and queued: {document_id}")

        return DocumentUploadResponse(
            document_id=document_id,
            filename=file.filename,
            status="pending",
            message="Document uploaded and queued for processing"
        )

    except Exception as e:
        logger.error(f"Error uploading document: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to upload document: {str(e)}")


@app.get("/api/documents/{document_id}", response_model=DocumentDetail)
async def get_document(
    document_id: str,
    x_user_id: str = Header(None)
):
    """Get document details"""
    with db_manager.get_session() as session:
        document = session.query(Document).filter(
            Document.id == document_id
        ).first()

        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        if document.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        return DocumentDetail(
            document_id=document.id,
            filename=document.filename,
            file_type=document.file_type,
            file_size_bytes=document.file_size_bytes,
            page_count=document.page_count,
            status=document.status,
            created_at=document.created_at.isoformat(),
            processed_at=document.processed_at.isoformat() if document.processed_at else None
        )


@app.get("/api/documents/{document_id}/notes", response_model=NoteDetail)
async def get_document_notes(
    document_id: str,
    x_user_id: str = Header(None)
):
    """Get generated notes for a document"""
    with db_manager.get_session() as session:
        document = session.query(Document).filter(
            Document.id == document_id
        ).first()

        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        if document.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        note = session.query(Note).filter(
            Note.document_id == document_id
        ).first()

        if not note:
            raise HTTPException(status_code=404, detail="Notes not yet generated")

        # Parse key points from JSON
        key_points = json.loads(note.key_points) if note.key_points else []

        return NoteDetail(
            note_id=note.id,
            document_id=note.document_id,
            title=note.title,
            summary=note.summary,
            key_points=key_points,
            created_at=note.created_at.isoformat()
        )


@app.post("/api/documents/{document_id}/regenerate-notes")
async def regenerate_notes(
    document_id: str,
    background_tasks: BackgroundTasks,
    x_user_id: str = Header(None)
):
    """Regenerate notes for a document"""
    with db_manager.get_session() as session:
        document = session.query(Document).filter(
            Document.id == document_id
        ).first()

        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        if document.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        # Download document from S3
        file_content = s3_client.get_file_content(document.s3_key)

        # Regenerate notes in background
        background_tasks.add_task(
            generate_notes,
            document_id,
            file_content,
            document.file_type,
            x_user_id
        )

        return {"message": "Notes regeneration queued", "document_id": document_id}


@app.get("/api/documents")
async def list_documents(
    x_user_id: str = Header(None),
    limit: int = 10,
    offset: int = 0
):
    """List user's documents"""
    with db_manager.get_session() as session:
        documents = session.query(Document).filter(
            Document.user_id == x_user_id
        ).order_by(Document.created_at.desc()).limit(limit).offset(offset).all()

        return {
            "count": len(documents),
            "documents": [
                {
                    "document_id": d.id,
                    "filename": d.filename,
                    "file_type": d.file_type,
                    "status": d.status,
                    "created_at": d.created_at.isoformat()
                }
                for d in documents
            ]
        }


@app.delete("/api/documents/{document_id}")
async def delete_document(
    document_id: str,
    x_user_id: str = Header(None)
):
    """Delete a document and its notes"""
    with db_manager.get_session() as session:
        document = session.query(Document).filter(
            Document.id == document_id
        ).first()

        if not document:
            raise HTTPException(status_code=404, detail="Document not found")

        if document.user_id != x_user_id and x_user_id != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

        try:
            # Delete from S3
            s3_client.delete_file(document.s3_key)

            # Delete notes from S3 if exists
            notes = session.query(Note).filter(Note.document_id == document_id).all()
            for note in notes:
                if note.s3_key:
                    s3_client.delete_file(note.s3_key)

            # Delete notes from database
            session.query(Note).filter(Note.document_id == document_id).delete()

            # Delete document from database
            session.delete(document)

            logger.info(f"Document deleted: {document_id}")

            return {"message": "Document deleted successfully", "document_id": document_id}

        except Exception as e:
            logger.error(f"Error deleting document: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to delete document: {str(e)}")


def extract_text_from_pdf(pdf_content: bytes) -> tuple[str, int]:
    """Extract text from PDF file"""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_pdf:
        temp_pdf.write(pdf_content)
        temp_pdf_path = temp_pdf.name

    try:
        with open(temp_pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            page_count = len(pdf_reader.pages)
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() + "\n"
        return text, page_count
    finally:
        os.unlink(temp_pdf_path)


def extract_text_from_docx(docx_content: bytes) -> str:
    """Extract text from DOCX file"""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".docx") as temp_docx:
        temp_docx.write(docx_content)
        temp_docx_path = temp_docx.name

    try:
        doc = DocxDocument(temp_docx_path)
        text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
        return text
    finally:
        os.unlink(temp_docx_path)


def process_document(document_id: str, file_content: bytes, file_type: str, user_id: str):
    """Process document and extract text"""
    try:
        logger.info(f"Processing document: {document_id}")

        # Update status
        with db_manager.get_session() as session:
            document = session.query(Document).filter(Document.id == document_id).first()
            document.status = "processing"

        # Extract text based on file type
        if file_type == "pdf":
            extracted_text, page_count = extract_text_from_pdf(file_content)
        elif file_type == "docx":
            extracted_text = extract_text_from_docx(file_content)
            page_count = None
        elif file_type == "txt":
            extracted_text = file_content.decode('utf-8')
            page_count = None
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

        # Update document
        with db_manager.get_session() as session:
            document = session.query(Document).filter(Document.id == document_id).first()
            document.page_count = page_count
            document.status = "completed"
            document.processed_at = datetime.utcnow()

        # Generate notes
        generate_notes(document_id, extracted_text, file_type, user_id)

        # Publish event
        kafka_producer.produce_event(
            topic="document.processed",
            event_type="document.processed",
            payload={
                "document_id": document_id,
                "extracted_text": extracted_text[:1000],  # First 1000 chars
                "full_text_length": len(extracted_text),
                "page_count": page_count
            },
            user_id=user_id,
            key=document_id
        )
        kafka_producer.flush()

        logger.info(f"Document processed: {document_id}")

    except Exception as e:
        logger.error(f"Error processing document {document_id}: {str(e)}")
        with db_manager.get_session() as session:
            document = session.query(Document).filter(Document.id == document_id).first()
            document.status = "failed"


def generate_notes(document_id: str, text_content: str, file_type: str, user_id: str):
    """Generate AI-powered notes from document text"""
    try:
        logger.info(f"Generating notes for document: {document_id}")

        # Mock note generation (replace with actual AI in production)
        title = f"Notes for document {document_id[:8]}"
        summary = f"Summary of the document: {text_content[:200]}..."

        # Extract key points (mock - use AI in production)
        sentences = text_content.split('.')[:5]
        key_points = [s.strip() for s in sentences if s.strip()]

        note_id = str(uuid.uuid4())

        # Save notes to database
        with db_manager.get_session() as session:
            note = Note(
                id=note_id,
                document_id=document_id,
                user_id=user_id,
                title=title,
                summary=summary,
                key_points=json.dumps(key_points),
                full_notes=text_content[:500]
            )
            session.add(note)

        # Publish event
        kafka_producer.produce_event(
            topic="notes.generated",
            event_type="notes.generated",
            payload={
                "note_id": note_id,
                "document_id": document_id,
                "summary": summary,
                "key_points_count": len(key_points)
            },
            user_id=user_id,
            key=document_id
        )
        kafka_producer.flush()

        logger.info(f"Notes generated for document: {document_id}")

    except Exception as e:
        logger.error(f"Error generating notes: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)
