# System Architecture - Cloud-Based Learning Platform

## Overview

The Cloud-Based Learning Platform is built on a modern microservices architecture using event-driven patterns with Apache Kafka for inter-service communication.

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Client Applications                          │
│                    (Web, Mobile, Desktop)                            │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             │ HTTPS
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         API Gateway                                  │
│              (Authentication, Rate Limiting, Routing)                │
└──────┬──────┬──────┬──────┬──────┬───────────────────────────────────┘
       │      │      │      │      │
       │      │      │      │      │
       ▼      ▼      ▼      ▼      ▼
┌──────────────────────────────────────────────────────────────────────┐
│                         Microservices Layer                          │
├──────────┬──────────┬──────────┬──────────────┬──────────────────────┤
│   TTS    │   STT    │   Chat   │  Document    │       Quiz           │
│ Service  │ Service  │ Service  │   Reader     │     Service          │
│          │          │          │   Service    │                      │
│ (8001)   │ (8002)   │ (8003)   │   (8004)     │     (8005)           │
└──────────┴──────────┴──────────┴──────────────┴──────────────────────┘
       │      │      │      │      │
       │      │      │      │      │  Event Publishing/Consuming
       ▼      ▼      ▼      ▼      ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      Apache Kafka Cluster                            │
│                   (3 Brokers + Zookeeper)                            │
├─────────────────────────────────────────────────────────────────────┤
│  Topics: document.*, quiz.*, audio.*, chat.*, notes.*               │
└─────────────────────────────────────────────────────────────────────┘
       │      │      │      │      │
       ▼      ▼      ▼      ▼      ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      Storage Layer                                   │
├──────────────────┬──────────────────┬───────────────────────────────┤
│   PostgreSQL     │       S3         │         Redis                 │
│   (Databases)    │   (Objects)      │       (Cache)                 │
│                  │                  │                               │
│  • STT DB        │  • TTS bucket    │  • Session data               │
│  • Chat DB       │  • STT bucket    │  • Rate limiting              │
│  • Document DB   │  • Chat bucket   │  • Temp storage               │
│  • Quiz DB       │  • Doc bucket    │                               │
│                  │  • Quiz bucket   │                               │
└──────────────────┴──────────────────┴───────────────────────────────┘
```

## Component Details

### API Gateway

**Technology**: FastAPI + HTTPX
**Port**: 8000
**Responsibilities**:
- Request routing to microservices
- JWT authentication and authorization
- Rate limiting (100 req/min per user)
- Request/response logging
- CORS handling

**Key Features**:
- Service discovery
- Health check aggregation
- User context injection (X-User-ID, X-Username headers)
- Token validation and renewal

### Microservices

#### 1. TTS Service (Text-to-Speech)

**Technology**: FastAPI + gTTS
**Port**: 8001
**Storage**: S3 bucket (tts-service-storage-*)

**Responsibilities**:
- Convert text to speech in multiple languages
- Generate audio files in MP3 format
- Store audio in isolated S3 bucket
- Publish audio.generation.completed events

**Resource Requirements**:
- CPU: 1 core
- Memory: 2GB
- Storage: S3 (no local storage)

#### 2. STT Service (Speech-to-Text)

**Technology**: FastAPI + SpeechRecognition
**Port**: 8002
**Storage**:
- S3 bucket (stt-service-storage-*)
- PostgreSQL database (stt_service_db)

**Responsibilities**:
- Transcribe audio files to text
- Support multiple audio formats (WAV, MP3, FLAC)
- Store transcription results
- Publish audio.transcription.completed events

**Resource Requirements**:
- CPU: 2 cores
- Memory: 4GB
- Storage: S3 + PostgreSQL

**Database Schema**:
```sql
transcriptions (
  id, user_id, filename, s3_key,
  transcription_text, language, confidence_score,
  status, created_at, completed_at
)
```

#### 3. Chat Service

**Technology**: FastAPI + OpenAI SDK
**Port**: 8003
**Storage**:
- S3 bucket (chat-service-storage-*)
- PostgreSQL database (chat_service_db)

**Responsibilities**:
- Provide conversational AI
- Maintain conversation context
- Store conversation history
- Archive deleted conversations to S3

**Resource Requirements**:
- CPU: 2 cores
- Memory: 4GB
- Storage: S3 + PostgreSQL

**Database Schema**:
```sql
conversations (
  id, user_id, title, message_count,
  created_at, updated_at
)

messages (
  id, conversation_id, user_id, role,
  content, metadata, created_at
)
```

#### 4. Document Reader Service

**Technology**: FastAPI + PyPDF2 + python-docx
**Port**: 8004
**Storage**:
- S3 bucket (document-reader-storage-*)
- PostgreSQL database (document_reader_db)

**Responsibilities**:
- Process PDF, DOCX, TXT documents
- Extract text and structure
- Generate AI-powered notes
- Publish document.processed and notes.generated events

**Resource Requirements**:
- CPU: 2 cores
- Memory: 4GB
- Storage: S3 + PostgreSQL

**Database Schema**:
```sql
documents (
  id, user_id, filename, file_type, s3_key,
  file_size_bytes, page_count, status,
  created_at, processed_at
)

notes (
  id, document_id, user_id, title,
  summary, key_points, full_notes, s3_key,
  created_at, updated_at
)
```

#### 5. Quiz Service

**Technology**: FastAPI
**Port**: 8005
**Storage**:
- S3 bucket (quiz-service-storage-*)
- PostgreSQL database (quiz_service_db)

**Responsibilities**:
- Generate quizzes from documents
- Create multiple question types
- Store quiz questions and answers
- Grade quiz submissions
- Publish quiz.generated events

**Resource Requirements**:
- CPU: 2 cores
- Memory: 4GB
- Storage: S3 + PostgreSQL

**Database Schema**:
```sql
quizzes (
  id, user_id, document_id, title,
  description, difficulty, question_count,
  status, created_at
)

questions (
  id, quiz_id, question_number, question_type,
  question_text, options, correct_answer,
  explanation, points
)

quiz_attempts (
  id, quiz_id, user_id, answers,
  score, max_score, percentage, completed_at
)
```

### Event Streaming - Apache Kafka

**Configuration**:
- 3 Kafka brokers
- 3 Zookeeper nodes
- Replication factor: 2
- Min in-sync replicas: 2

**Topics**:

| Topic | Producer | Consumer | Retention |
|-------|----------|----------|-----------|
| document.uploaded | Document Reader | - | 7 days |
| document.processed | Document Reader | Quiz Service | 7 days |
| notes.generated | Document Reader | Quiz, Chat | 7 days |
| quiz.requested | API Gateway | Quiz Service | 7 days |
| quiz.generated | Quiz Service | - | 7 days |
| audio.transcription.requested | API Gateway | STT Service | 7 days |
| audio.transcription.completed | STT Service | - | 7 days |
| audio.generation.requested | API Gateway | TTS Service | 7 days |
| audio.generation.completed | TTS Service | - | 7 days |
| chat.message | Chat Service | Analytics | 30 days |

### Storage Layer

#### PostgreSQL

**Version**: 15
**Configuration**:
- Separate database per service
- Connection pooling (5-10 connections per service)
- Automated backups

**Databases**:
- stt_service_db
- chat_service_db
- document_reader_db
- quiz_service_db

#### Amazon S3

**Configuration**:
- Separate bucket per service
- Versioning enabled
- Server-side encryption (AES-256)
- Lifecycle policies for cost optimization

**Buckets**:
- tts-service-storage-{env}
- stt-service-storage-{env}
- chat-service-storage-{env}
- document-reader-storage-{env}
- quiz-service-storage-{env}

#### Redis

**Version**: 7
**Purpose**:
- Session storage (optional)
- Rate limiting counters
- Caching layer
- Temporary data storage

## Communication Patterns

### Synchronous Communication

Client → API Gateway → Microservice → Response

Used for:
- Real-time requests (chat, TTS)
- CRUD operations
- Authentication

### Asynchronous Communication

Service A → Kafka Topic → Service B

Used for:
- Document processing
- Quiz generation
- Event logging
- Analytics

### Storage Isolation

Each service has:
- Dedicated S3 bucket
- Dedicated database/schema
- No direct access to other services' storage
- Data sharing only through Kafka events

## Security Architecture

### Authentication Flow

```
1. Client → POST /auth/login → API Gateway
2. API Gateway validates credentials
3. API Gateway generates JWT token
4. Client receives token
5. Client → Request + Bearer Token → API Gateway
6. API Gateway validates token
7. API Gateway injects user context
8. Request forwarded to microservice
```

### Authorization

- JWT-based authentication
- User context propagation via headers
- Service-level access control
- Resource ownership verification

### Data Security

- TLS/HTTPS for all external communication
- Encrypted S3 storage
- Encrypted database connections
- Secrets management (environment variables)

## Scalability Considerations

### Horizontal Scaling

- API Gateway: Load balanced (ALB)
- Microservices: Auto-scaling groups
- Kafka: Add brokers
- PostgreSQL: Read replicas

### Vertical Scaling

- Increase container resources
- Upgrade instance types
- Optimize database queries

### Caching Strategy

- Redis for session data
- S3 presigned URLs (1-hour expiry)
- API Gateway response caching
- Database query result caching

## High Availability

### Service Level
- Multiple instances per service
- Health checks and auto-restart
- Graceful degradation

### Data Level
- PostgreSQL Multi-AZ deployment
- S3 cross-region replication
- Kafka multi-broker setup
- Regular backups

### Network Level
- Multiple availability zones
- Load balancer health checks
- Circuit breakers
- Retry mechanisms

## Monitoring and Observability

### Metrics
- Service health status
- Request latency
- Error rates
- Kafka consumer lag
- Database connections
- S3 storage usage

### Logging
- Structured JSON logs
- Centralized log aggregation
- Request tracing
- Error tracking

### Alerting
- Service down alerts
- High error rate alerts
- Resource utilization alerts
- Kafka consumer lag alerts

## Deployment Architecture

### Development
- Docker Compose on single host
- LocalStack for AWS simulation
- In-memory databases

### Staging
- AWS ECS/EKS
- RDS for databases
- Real S3 buckets
- MSK for Kafka

### Production
- Multi-AZ deployment
- Auto-scaling enabled
- WAF and Shield
- CloudFront CDN
- Monitoring and alerting
