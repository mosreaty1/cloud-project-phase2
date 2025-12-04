# Deployment Guide - Cloud-Based Learning Platform

## Prerequisites

### Local Development
- Docker Engine 20.10+
- Docker Compose 2.0+
- Minimum 16GB RAM
- 50GB free disk space

### AWS Deployment (Phase 3)
- AWS Account with appropriate IAM permissions
- AWS CLI configured
- Terraform installed (optional, for infrastructure as code)

## Environment Configuration

### 1. Create Environment File

Copy the example environment file and configure your values:

```bash
cp .env.example .env
```

Edit `.env` with your configuration:

```bash
# Required AWS Configuration
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key

# Required Database Configuration
POSTGRES_PASSWORD=your_secure_password

# Required JWT Configuration
JWT_SECRET_KEY=your_secure_random_key

# Optional: AI Service API Keys
OPENAI_API_KEY=your_openai_api_key
```

### 2. Generate JWT Secret

```bash
# Generate a secure random key
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Local Deployment

### Quick Start

```bash
# 1. Build all services
docker-compose build

# 2. Start all services
docker-compose up -d

# 3. Check service health
docker-compose ps

# 4. View logs
docker-compose logs -f
```

### Service URLs

| Service | URL | Description |
|---------|-----|-------------|
| API Gateway | http://localhost:8000 | Main entry point |
| TTS Service | http://localhost:8001 | Direct access (dev only) |
| STT Service | http://localhost:8002 | Direct access (dev only) |
| Chat Service | http://localhost:8003 | Direct access (dev only) |
| Document Reader | http://localhost:8004 | Direct access (dev only) |
| Quiz Service | http://localhost:8005 | Direct access (dev only) |
| Kafka UI | http://localhost:9000 | Kafka monitoring |

### Verify Deployment

```bash
# Check API Gateway health
curl http://localhost:8000/health

# Check all services
for port in 8000 8001 8002 8003 8004 8005; do
  echo "Checking port $port..."
  curl -s http://localhost:$port/health | jq
done
```

## Step-by-Step Deployment

### 1. Start Infrastructure Services

Start databases and Kafka first:

```bash
# Start Zookeeper
docker-compose up -d zookeeper-1 zookeeper-2 zookeeper-3

# Wait for Zookeeper to be ready (10 seconds)
sleep 10

# Start Kafka brokers
docker-compose up -d kafka-1 kafka-2 kafka-3

# Wait for Kafka to be ready (30 seconds)
sleep 30

# Initialize Kafka topics
docker-compose up kafka-init

# Start databases
docker-compose up -d postgres redis
```

### 2. Start Microservices

```bash
# Start all microservices
docker-compose up -d tts-service stt-service chat-service document-reader-service quiz-service

# Wait for services to be ready
sleep 20
```

### 3. Start API Gateway

```bash
# Start API Gateway
docker-compose up -d api-gateway

# Check if everything is running
docker-compose ps
```

### 4. Start Monitoring

```bash
# Start Kafka UI
docker-compose up -d kafka-ui
```

## Testing the Deployment

### 1. Authentication

```bash
# Register a user
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "testpass123",
    "email": "test@example.com"
  }'

# Login and get token
TOKEN=$(curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "testpass123"
  }' | jq -r '.access_token')

echo "Token: $TOKEN"
```

### 2. Test TTS Service

```bash
# Generate speech
curl -X POST http://localhost:8000/api/tts/synthesize \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Hello, this is a test of the text to speech service",
    "language": "en"
  }' | jq
```

### 3. Test Document Upload

```bash
# Upload a document
curl -X POST http://localhost:8000/api/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample.pdf"
```

### 4. Test Chat Service

```bash
# Send a chat message
curl -X POST http://localhost:8000/api/chat/message \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is machine learning?"
  }' | jq
```

## Monitoring and Logs

### View Service Logs

```bash
# View all logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f api-gateway
docker-compose logs -f tts-service
docker-compose logs -f kafka-1

# View last 100 lines
docker-compose logs --tail=100 -f
```

### Kafka Monitoring

Access Kafka UI at http://localhost:9000

Features:
- View topics and messages
- Monitor consumer groups
- Check broker health
- Inspect message content

### Database Access

```bash
# Connect to PostgreSQL
docker exec -it postgres psql -U learning_platform -d stt_service_db

# List databases
\l

# Connect to specific database
\c document_reader_db

# List tables
\dt
```

### Redis Access

```bash
# Connect to Redis
docker exec -it redis redis-cli

# Check keys
KEYS *

# Monitor commands
MONITOR
```

## Troubleshooting

### Services Not Starting

```bash
# Check service status
docker-compose ps

# View service logs
docker-compose logs [service-name]

# Restart specific service
docker-compose restart [service-name]

# Rebuild and restart
docker-compose up -d --build [service-name]
```

### Kafka Connection Issues

```bash
# Check Kafka broker health
docker exec kafka-1 kafka-broker-api-versions --bootstrap-server localhost:9092

# List topics
docker exec kafka-1 kafka-topics --list --bootstrap-server localhost:9092

# Check consumer groups
docker exec kafka-1 kafka-consumer-groups --list --bootstrap-server localhost:9092
```

### Database Connection Issues

```bash
# Check PostgreSQL logs
docker-compose logs postgres

# Test connection
docker exec postgres pg_isready -U learning_platform

# Reset database
docker-compose down -v
docker-compose up -d postgres
```

### Port Conflicts

If ports are already in use, modify the port mappings in `docker-compose.yml`:

```yaml
ports:
  - "8080:8000"  # Change 8000 to 8080
```

### Out of Memory

Increase Docker memory allocation:
- Docker Desktop: Settings → Resources → Memory (set to 8GB minimum)

Or reduce service count:

```bash
# Start minimal setup
docker-compose up -d postgres redis kafka-1 api-gateway tts-service
```

## Scaling Services

### Horizontal Scaling

Scale individual microservices:

```bash
# Scale TTS service to 3 instances
docker-compose up -d --scale tts-service=3

# Scale chat service to 2 instances
docker-compose up -d --scale chat-service=2
```

Note: Update API Gateway load balancing configuration for production deployments.

### Vertical Scaling

Modify resource limits in `docker-compose.yml`:

```yaml
tts-service:
  deploy:
    resources:
      limits:
        cpus: '2'
        memory: 4G
      reservations:
        cpus: '1'
        memory: 2G
```

## Data Backup

### Database Backup

```bash
# Backup all databases
docker exec postgres pg_dumpall -U learning_platform > backup_$(date +%Y%m%d).sql

# Backup specific database
docker exec postgres pg_dump -U learning_platform document_reader_db > document_db_backup.sql

# Restore database
cat backup.sql | docker exec -i postgres psql -U learning_platform
```

### Kafka Topic Backup

```bash
# Export topic messages
docker exec kafka-1 kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic document.processed \
  --from-beginning \
  --max-messages 1000 > topic_backup.json
```

## Shutdown

### Graceful Shutdown

```bash
# Stop all services
docker-compose down

# Stop and remove volumes (WARNING: deletes all data)
docker-compose down -v

# Stop specific service
docker-compose stop api-gateway
```

### Clean Up

```bash
# Remove stopped containers
docker-compose rm

# Remove unused images
docker image prune -a

# Remove unused volumes
docker volume prune

# Complete cleanup
docker system prune -a --volumes
```

## Production Deployment Checklist

- [ ] Change all default passwords
- [ ] Generate secure JWT secret
- [ ] Configure AWS credentials securely (IAM roles)
- [ ] Enable SSL/TLS on API Gateway
- [ ] Set up proper logging aggregation
- [ ] Configure monitoring and alerting
- [ ] Set up automated backups
- [ ] Configure auto-scaling policies
- [ ] Enable database encryption
- [ ] Set up VPC and security groups
- [ ] Configure rate limiting
- [ ] Set up CI/CD pipeline
- [ ] Document disaster recovery procedures

## Next Steps

1. **Phase 3**: Deploy to AWS using EC2, ECS, or EKS
2. **Implement CI/CD**: Automate builds and deployments
3. **Add Monitoring**: Integrate CloudWatch, Prometheus, Grafana
4. **Security Hardening**: Implement WAF, secrets management
5. **Performance Optimization**: Add caching, CDN
