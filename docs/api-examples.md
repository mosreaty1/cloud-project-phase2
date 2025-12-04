# API Usage Examples

## Table of Contents
- [Authentication](#authentication)
- [TTS Service](#tts-service)
- [STT Service](#stt-service)
- [Chat Service](#chat-service)
- [Document Reader Service](#document-reader-service)
- [Quiz Service](#quiz-service)

## Authentication

All API requests (except authentication endpoints) require a Bearer token in the Authorization header.

### Register a New User

```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "student123",
    "password": "securepass123",
    "email": "student@example.com"
  }'
```

**Response:**
```json
{
  "message": "User registered successfully",
  "user_id": "user_1234",
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

### Login

```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "username": "student123",
    "password": "securepass123"
  }'
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user_id": "user_1234",
  "username": "student123"
}
```

### Verify Token

```bash
TOKEN="your_access_token_here"

curl -X GET http://localhost:8000/auth/verify \
  -H "Authorization: Bearer $TOKEN"
```

## TTS Service

### Generate Speech from Text

```bash
curl -X POST http://localhost:8000/api/tts/synthesize \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Welcome to the cloud-based learning platform. This is an example of text to speech conversion.",
    "language": "en",
    "slow": false
  }'
```

**Response:**
```json
{
  "audio_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "s3_key": "audio/user_1234/550e8400-e29b-41d4-a716-446655440000.mp3",
  "s3_uri": "s3://tts-service-storage-dev/audio/user_1234/...",
  "download_url": "https://s3.amazonaws.com/...",
  "created_at": "2025-12-04T10:30:00Z"
}
```

### Retrieve Audio File

```bash
curl -X GET http://localhost:8000/api/tts/audio/550e8400-e29b-41d4-a716-446655440000 \
  -H "Authorization: Bearer $TOKEN"
```

### List Audio Files

```bash
curl -X GET http://localhost:8000/api/tts/audio?limit=10 \
  -H "Authorization: Bearer $TOKEN"
```

### Delete Audio File

```bash
curl -X DELETE http://localhost:8000/api/tts/audio/550e8400-e29b-41d4-a716-446655440000 \
  -H "Authorization: Bearer $TOKEN"
```

## STT Service

### Transcribe Audio File

```bash
curl -X POST http://localhost:8000/api/stt/transcribe \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@recording.wav" \
  -F "language=en-US"
```

**Response:**
```json
{
  "transcription_id": "660e8400-e29b-41d4-a716-446655440001",
  "status": "pending",
  "message": "Transcription queued for processing"
}
```

### Get Transcription Result

```bash
curl -X GET http://localhost:8000/api/stt/transcription/660e8400-e29b-41d4-a716-446655440001 \
  -H "Authorization: Bearer $TOKEN"
```

**Response:**
```json
{
  "transcription_id": "660e8400-e29b-41d4-a716-446655440001",
  "filename": "recording.wav",
  "transcription_text": "This is the transcribed text from the audio file",
  "language": "en-US",
  "confidence_score": 0.95,
  "duration_seconds": 45.3,
  "status": "completed",
  "created_at": "2025-12-04T10:30:00Z",
  "completed_at": "2025-12-04T10:31:15Z"
}
```

### List Transcriptions

```bash
curl -X GET "http://localhost:8000/api/stt/transcriptions?limit=10&offset=0" \
  -H "Authorization: Bearer $TOKEN"
```

## Chat Service

### Send Chat Message (New Conversation)

```bash
curl -X POST http://localhost:8000/api/chat/message \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is machine learning?"
  }'
```

**Response:**
```json
{
  "conversation_id": "770e8400-e29b-41d4-a716-446655440002",
  "message_id": "880e8400-e29b-41d4-a716-446655440003",
  "role": "assistant",
  "content": "Machine learning is a subset of artificial intelligence that enables systems to learn and improve from experience without being explicitly programmed...",
  "created_at": "2025-12-04T10:30:00Z"
}
```

### Continue Conversation

```bash
curl -X POST http://localhost:8000/api/chat/message \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Can you give me an example?",
    "conversation_id": "770e8400-e29b-41d4-a716-446655440002"
  }'
```

### List Conversations

```bash
curl -X GET "http://localhost:8000/api/chat/conversations?limit=10" \
  -H "Authorization: Bearer $TOKEN"
```

### Get Conversation History

```bash
curl -X GET http://localhost:8000/api/chat/conversations/770e8400-e29b-41d4-a716-446655440002 \
  -H "Authorization: Bearer $TOKEN"
```

**Response:**
```json
{
  "conversation_id": "770e8400-e29b-41d4-a716-446655440002",
  "title": "What is machine learning?",
  "messages": [
    {
      "message_id": "msg_001",
      "role": "user",
      "content": "What is machine learning?",
      "created_at": "2025-12-04T10:30:00Z"
    },
    {
      "message_id": "msg_002",
      "role": "assistant",
      "content": "Machine learning is...",
      "created_at": "2025-12-04T10:30:05Z"
    }
  ]
}
```

## Document Reader Service

### Upload Document

```bash
curl -X POST http://localhost:8000/api/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@lecture_notes.pdf"
```

**Response:**
```json
{
  "document_id": "990e8400-e29b-41d4-a716-446655440004",
  "filename": "lecture_notes.pdf",
  "status": "pending",
  "message": "Document uploaded and queued for processing"
}
```

### Get Document Details

```bash
curl -X GET http://localhost:8000/api/documents/990e8400-e29b-41d4-a716-446655440004 \
  -H "Authorization: Bearer $TOKEN"
```

**Response:**
```json
{
  "document_id": "990e8400-e29b-41d4-a716-446655440004",
  "filename": "lecture_notes.pdf",
  "file_type": "pdf",
  "file_size_bytes": 1048576,
  "page_count": 25,
  "status": "completed",
  "created_at": "2025-12-04T10:30:00Z",
  "processed_at": "2025-12-04T10:32:00Z"
}
```

### Get Generated Notes

```bash
curl -X GET http://localhost:8000/api/documents/990e8400-e29b-41d4-a716-446655440004/notes \
  -H "Authorization: Bearer $TOKEN"
```

**Response:**
```json
{
  "note_id": "aa0e8400-e29b-41d4-a716-446655440005",
  "document_id": "990e8400-e29b-41d4-a716-446655440004",
  "title": "Machine Learning Fundamentals",
  "summary": "This document covers the fundamentals of machine learning including supervised learning, unsupervised learning, and neural networks...",
  "key_points": [
    "Machine learning algorithms learn from data",
    "Supervised learning uses labeled data",
    "Neural networks mimic biological neurons",
    "Deep learning uses multiple layers"
  ],
  "created_at": "2025-12-04T10:32:00Z"
}
```

### Regenerate Notes

```bash
curl -X POST http://localhost:8000/api/documents/990e8400-e29b-41d4-a716-446655440004/regenerate-notes \
  -H "Authorization: Bearer $TOKEN"
```

### List Documents

```bash
curl -X GET "http://localhost:8000/api/documents?limit=10" \
  -H "Authorization: Bearer $TOKEN"
```

## Quiz Service

### Generate Quiz from Document

```bash
curl -X POST http://localhost:8000/api/quiz/generate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "document_id": "990e8400-e29b-41d4-a716-446655440004",
    "question_count": 10,
    "difficulty": "medium"
  }'
```

**Response:**
```json
{
  "quiz_id": "bb0e8400-e29b-41d4-a716-446655440006",
  "title": "Quiz for Document 990e8400",
  "description": "Auto-generated quiz from document content",
  "question_count": 10,
  "difficulty": "medium",
  "status": "pending",
  "created_at": "2025-12-04T10:35:00Z"
}
```

### Get Quiz Questions

```bash
curl -X GET http://localhost:8000/api/quiz/bb0e8400-e29b-41d4-a716-446655440006 \
  -H "Authorization: Bearer $TOKEN"
```

**Response:**
```json
{
  "quiz_id": "bb0e8400-e29b-41d4-a716-446655440006",
  "title": "Machine Learning Quiz",
  "description": "Auto-generated quiz from document content",
  "difficulty": "medium",
  "questions": [
    {
      "question_id": "q1",
      "question_number": 1,
      "question_type": "multiple_choice",
      "question_text": "What is supervised learning?",
      "options": [
        "Learning from labeled data",
        "Learning from unlabeled data",
        "Learning without any data",
        "Learning from images only"
      ],
      "points": 1
    }
  ]
}
```

### Submit Quiz Answers

```bash
curl -X POST http://localhost:8000/api/quiz/bb0e8400-e29b-41d4-a716-446655440006/submit \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "answers": {
      "q1": "Learning from labeled data",
      "q2": "Neural networks",
      "q3": "Backpropagation"
    }
  }'
```

**Response:**
```json
{
  "attempt_id": "cc0e8400-e29b-41d4-a716-446655440007",
  "quiz_id": "bb0e8400-e29b-41d4-a716-446655440006",
  "score": 8,
  "max_score": 10,
  "percentage": 80.0,
  "correct_answers": 8,
  "total_questions": 10,
  "detailed_results": [
    {
      "question_id": "q1",
      "question_text": "What is supervised learning?",
      "user_answer": "Learning from labeled data",
      "correct_answer": "Learning from labeled data",
      "is_correct": true,
      "points_earned": 1,
      "explanation": "Supervised learning uses labeled training data..."
    }
  ]
}
```

### Get Quiz Results

```bash
curl -X GET http://localhost:8000/api/quiz/bb0e8400-e29b-41d4-a716-446655440006/results \
  -H "Authorization: Bearer $TOKEN"
```

### Get Quiz History

```bash
curl -X GET "http://localhost:8000/api/quiz/history?limit=10" \
  -H "Authorization: Bearer $TOKEN"
```

## Python Client Examples

### Complete Workflow Example

```python
import requests
import json

BASE_URL = "http://localhost:8000"

# 1. Register and login
def authenticate():
    # Register
    register_data = {
        "username": "student123",
        "password": "securepass123",
        "email": "student@example.com"
    }
    response = requests.post(f"{BASE_URL}/auth/register", json=register_data)
    token = response.json()["access_token"]
    return token

# 2. Upload document
def upload_document(token, file_path):
    headers = {"Authorization": f"Bearer {token}"}
    files = {"file": open(file_path, "rb")}
    response = requests.post(f"{BASE_URL}/api/documents/upload", headers=headers, files=files)
    return response.json()["document_id"]

# 3. Generate quiz
def generate_quiz(token, document_id):
    headers = {"Authorization": f"Bearer {token}"}
    data = {
        "document_id": document_id,
        "question_count": 10,
        "difficulty": "medium"
    }
    response = requests.post(f"{BASE_URL}/api/quiz/generate", headers=headers, json=data)
    return response.json()["quiz_id"]

# 4. Take quiz
def take_quiz(token, quiz_id):
    headers = {"Authorization": f"Bearer {token}"}

    # Get questions
    response = requests.get(f"{BASE_URL}/api/quiz/{quiz_id}", headers=headers)
    quiz = response.json()

    # Submit answers
    answers = {}
    for q in quiz["questions"]:
        # Mock answer selection
        if q["question_type"] == "multiple_choice":
            answers[q["question_id"]] = q["options"][0]

    response = requests.post(
        f"{BASE_URL}/api/quiz/{quiz_id}/submit",
        headers=headers,
        json={"answers": answers}
    )
    return response.json()

# Execute workflow
token = authenticate()
doc_id = upload_document(token, "lecture_notes.pdf")
quiz_id = generate_quiz(token, doc_id)
results = take_quiz(token, quiz_id)
print(f"Quiz score: {results['score']}/{results['max_score']}")
```
