# Cloud-Based Learning Platform - Phase 2

## Overview
This is a comprehensive cloud-based learning platform with AI-powered educational services built on microservices architecture, Apache Kafka event streaming, and AWS infrastructure.

## Architecture

### Microservices
1. **TTS Service** - Text-to-Speech conversion
2. **STT Service** - Speech-to-Text transcription
3. **Chat Service** - AI-powered conversational interface
4. **Document Reader Service** - Document processing and note generation
5. **Quiz Service** - Automated quiz generation from documents

### Infrastructure Components
- **Apache Kafka** - Event streaming platform (3 brokers + Zookeeper ensemble)
- **API Gateway** - Kong-based API gateway for routing and authentication
- **PostgreSQL** - Isolated databases per service
- **Redis** - Caching layer
- **S3** - Isolated object storage per service

## Quick Start

### Prerequisites
- Docker and Docker Compose
- AWS credentials configured
- Minimum 16GB RAM recommended

### Local Development

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop all services
docker-compose down
```

### Service Endpoints
- API Gateway: http://localhost:8000
- TTS Service: http://localhost:8001
- STT Service: http://localhost:8002
- Chat Service: http://localhost:8003
- Document Reader: http://localhost:8004
- Quiz Service: http://localhost:8005
- Kafka UI: http://localhost:9000

## API Documentation

### TTS Service
- `POST /api/tts/synthesize` - Generate speech from text
- `GET /api/tts/audio/{id}` - Retrieve generated audio
- `DELETE /api/tts/audio/{id}` - Delete audio file

### STT Service
- `POST /api/stt/transcribe` - Upload audio and transcribe
- `GET /api/stt/transcription/{id}` - Get transcription result
- `GET /api/stt/transcriptions` - List user transcriptions

### Chat Service
- `POST /api/chat/message` - Send message and get response
- `GET /api/chat/conversations` - List user conversations
- `GET /api/chat/conversations/{id}` - Get conversation history
- `DELETE /api/chat/conversations/{id}` - Delete conversation

### Document Reader Service
- `POST /api/documents/upload` - Upload document
- `GET /api/documents/{id}` - Get document details
- `GET /api/documents/{id}/notes` - Get generated notes
- `POST /api/documents/{id}/regenerate-notes` - Regenerate notes
- `GET /api/documents` - List user documents
- `DELETE /api/documents/{id}` - Delete document

### Quiz Service
- `POST /api/quiz/generate` - Generate quiz from document
- `GET /api/quiz/{id}` - Get quiz questions
- `POST /api/quiz/{id}/submit` - Submit quiz answers
- `GET /api/quiz/{id}/results` - Get quiz results and feedback
- `GET /api/quiz/history` - Get user's quiz history

## Kafka Topics

| Topic | Producer | Consumer | Purpose |
|-------|----------|----------|---------|
| document.uploaded | Document Reader | - | Document upload notification |
| document.processed | Document Reader | Quiz Service | Document processing complete |
| notes.generated | Document Reader | Quiz Service | Notes generation complete |
| quiz.requested | Quiz Service | - | Quiz generation requested |
| quiz.generated | Quiz Service | - | Quiz creation completed |
| audio.transcription.requested | STT Service | - | Transcription requested |
| audio.transcription.completed | STT Service | - | Transcription completed |
| audio.generation.requested | TTS Service | - | Speech generation requested |
| audio.generation.completed | TTS Service | - | Speech generation completed |
| chat.message | Chat Service | - | Chat interaction logged |

## Storage Isolation

Each service has isolated storage:
- **S3 Buckets**: `{service-name}-storage-{env}`
- **PostgreSQL**: Separate database per service
- **No cross-service storage access** - data shared via Kafka events only

## Development

### Adding a New Service
1. Create directory in `services/`
2. Add Dockerfile
3. Implement FastAPI application
4. Add Kafka producer/consumer
5. Update docker-compose.yml
6. Update API Gateway routes

### Environment Variables
Copy `.env.example` to `.env` and configure:
- AWS credentials
- Database passwords
- Kafka configuration
- API keys for AI services

## Deployment

### AWS Deployment
See `docs/aws-deployment.md` for detailed AWS deployment instructions.

### Container Registry
```bash
# Build and push images
./scripts/build-and-push.sh
```

## Monitoring

- Kafka UI: http://localhost:9000
- Service health: `GET /health` on each service
- Logs: `docker-compose logs -f [service-name]`

## License
Educational project for cloud computing course.
