# Kafka Architecture Documentation

## Overview
This document describes the Kafka cluster architecture and event-driven communication patterns used in the learning platform.

## Cluster Architecture

### Zookeeper Ensemble
- **3-node Zookeeper cluster** for high availability
- Ports: 2181, 2182, 2183
- Configuration: Quorum-based consensus
- Purpose: Kafka cluster coordination and metadata management

### Kafka Brokers
- **3 Kafka brokers** for fault tolerance
- Broker IDs: 1, 2, 3
- Internal ports: 9092, 9093, 9094
- External ports: 19092, 19093, 19094
- Replication factor: 2 (minimum)
- Min in-sync replicas: 2

## Topic Configuration

| Topic Name | Partitions | Replication | Retention | Producer | Consumer |
|------------|-----------|-------------|-----------|----------|----------|
| document.uploaded | 3 | 2 | 7 days | Document Reader | - |
| document.processed | 3 | 2 | 7 days | Document Reader | Quiz Service |
| notes.generated | 3 | 2 | 7 days | Document Reader | Quiz Service, Chat Service |
| quiz.requested | 3 | 2 | 7 days | API Gateway | Quiz Service |
| quiz.generated | 3 | 2 | 7 days | Quiz Service | - |
| audio.transcription.requested | 3 | 2 | 7 days | API Gateway | STT Service |
| audio.transcription.completed | 3 | 2 | 7 days | STT Service | - |
| audio.generation.requested | 3 | 2 | 7 days | API Gateway | TTS Service |
| audio.generation.completed | 3 | 2 | 7 days | TTS Service | - |
| chat.message | 3 | 2 | 30 days | Chat Service | Analytics (future) |

## Event-Driven Patterns

### 1. Event Notification Pattern
Used when one service needs to notify others of a state change without expecting a response.

**Example: Document Upload**
```
User → Document Reader Service → Kafka (document.uploaded) → Audit Log
```

### 2. Event Sourcing Pattern
Store all state changes as events for audit trail and debugging.

**Example: Quiz Generation**
```
Quiz Service → Kafka (quiz.requested) → [Event Log]
Quiz Service → Kafka (quiz.generated) → [Event Log]
```

### 3. CQRS Pattern (Command Query Responsibility Segregation)
Separate read and write operations using events.

**Example: Document Processing**
```
Write: Document Reader → Kafka (document.processed)
Read: Quiz Service consumes → Stores in its own read model
```

### 4. Saga Pattern
Manage distributed transactions across services.

**Example: Document-to-Quiz Flow**
```
1. Document Reader → document.processed (includes extracted text)
2. Quiz Service consumes → Generates quiz
3. Quiz Service → quiz.generated (includes quiz data)
4. If failure → Compensation logic
```

## Message Schema Standards

### Standard Event Envelope
```json
{
  "event_id": "uuid-v4",
  "event_type": "document.processed",
  "timestamp": "2025-12-04T10:30:00Z",
  "version": "1.0",
  "source_service": "document-reader-service",
  "correlation_id": "request-tracking-id",
  "user_id": "user-identifier",
  "payload": {
    // Event-specific data
  }
}
```

### Example Events

#### document.processed
```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "event_type": "document.processed",
  "timestamp": "2025-12-04T10:30:00Z",
  "version": "1.0",
  "source_service": "document-reader-service",
  "correlation_id": "req-123",
  "user_id": "user-456",
  "payload": {
    "document_id": "doc-789",
    "filename": "machine-learning-notes.pdf",
    "extracted_text": "Full text content...",
    "page_count": 45,
    "notes_summary": "Key points extracted...",
    "s3_key": "documents/doc-789.pdf"
  }
}
```

#### quiz.generated
```json
{
  "event_id": "660e8400-e29b-41d4-a716-446655440001",
  "event_type": "quiz.generated",
  "timestamp": "2025-12-04T10:35:00Z",
  "version": "1.0",
  "source_service": "quiz-service",
  "correlation_id": "req-123",
  "user_id": "user-456",
  "payload": {
    "quiz_id": "quiz-101",
    "document_id": "doc-789",
    "question_count": 10,
    "difficulty": "medium",
    "s3_key": "quizzes/quiz-101.json"
  }
}
```

## Consumer Groups

Each service has its own consumer group to enable independent processing:

- `document-reader-consumer-group`
- `quiz-service-consumer-group`
- `chat-service-consumer-group`
- `stt-service-consumer-group`
- `tts-service-consumer-group`

## Monitoring and Operations

### Kafka UI
- URL: http://localhost:9000
- Features: Topic browsing, message inspection, consumer lag monitoring

### Key Metrics to Monitor
1. **Consumer Lag** - Messages waiting to be processed
2. **Throughput** - Messages per second
3. **Replication Status** - Under-replicated partitions
4. **Broker Health** - CPU, memory, disk usage
5. **Topic Size** - Monitor retention and cleanup

### Troubleshooting Commands

```bash
# List all topics
docker exec kafka-1 kafka-topics.sh --list --bootstrap-server localhost:9092

# Describe a topic
docker exec kafka-1 kafka-topics.sh --describe --topic document.processed --bootstrap-server localhost:9092

# Check consumer group status
docker exec kafka-1 kafka-consumer-groups.sh --describe --group quiz-service-consumer-group --bootstrap-server localhost:9092

# Produce test message
docker exec -it kafka-1 kafka-console-producer.sh --topic document.processed --bootstrap-server localhost:9092

# Consume messages
docker exec -it kafka-1 kafka-console-consumer.sh --topic document.processed --from-beginning --bootstrap-server localhost:9092
```

## High Availability Considerations

### Replication
- Minimum replication factor: 2
- Ensures data survives single broker failure
- In-sync replicas (ISR) requirement: 2

### Producer Configuration
```python
producer_config = {
    'acks': 'all',  # Wait for all in-sync replicas
    'retries': 3,
    'max_in_flight_requests_per_connection': 1,  # Ensure ordering
    'enable_idempotence': True  # Prevent duplicates
}
```

### Consumer Configuration
```python
consumer_config = {
    'enable_auto_commit': False,  # Manual commit for reliability
    'auto_offset_reset': 'earliest',
    'max_poll_records': 100,
    'session_timeout_ms': 30000
}
```

## Security (Production Considerations)

### Authentication
- Implement SASL/SCRAM for client authentication
- Use separate credentials per service

### Authorization
- Configure ACLs per topic
- Limit producer/consumer permissions

### Encryption
- Enable TLS for data in transit
- Encrypt sensitive message payloads

## Scalability

### Horizontal Scaling
- Add more partitions to topics for parallel processing
- Add more consumer instances to consumer groups
- Add more Kafka brokers for increased throughput

### Partition Strategy
- Use document_id or user_id as partition key for related events
- Ensures ordered processing of related events

## Backup and Recovery

### Data Retention
- Default: 7 days for most topics
- Chat messages: 30 days
- Adjust based on compliance requirements

### Disaster Recovery
- Regular backups of Zookeeper data
- Document topic schemas and configurations
- Implement replay capability for critical events
