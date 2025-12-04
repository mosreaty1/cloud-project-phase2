#!/bin/bash
# Quick start script for the learning platform

set -e

echo "🚀 Starting Cloud-Based Learning Platform..."

# Check if .env exists
if [ ! -f .env ]; then
    echo "⚠️  No .env file found. Copying from .env.example..."
    cp .env.example .env
    echo "⚠️  Please edit .env file with your configuration before proceeding."
    echo "Press Enter to continue after editing .env, or Ctrl+C to abort..."
    read
fi

# Start infrastructure first
echo "📦 Starting infrastructure services..."
docker-compose up -d zookeeper-1 zookeeper-2 zookeeper-3

echo "⏳ Waiting for Zookeeper to be ready (10 seconds)..."
sleep 10

echo "📦 Starting Kafka brokers..."
docker-compose up -d kafka-1 kafka-2 kafka-3

echo "⏳ Waiting for Kafka to be ready (30 seconds)..."
sleep 30

echo "📦 Initializing Kafka topics..."
docker-compose up kafka-init

echo "📦 Starting databases..."
docker-compose up -d postgres redis

echo "⏳ Waiting for databases to be ready (15 seconds)..."
sleep 15

# Start microservices
echo "🔧 Starting microservices..."
docker-compose up -d tts-service stt-service chat-service document-reader-service quiz-service

echo "⏳ Waiting for microservices to be ready (20 seconds)..."
sleep 20

# Start API Gateway
echo "🌐 Starting API Gateway..."
docker-compose up -d api-gateway

echo "⏳ Waiting for API Gateway to be ready (10 seconds)..."
sleep 10

# Start monitoring
echo "📊 Starting Kafka UI..."
docker-compose up -d kafka-ui

echo ""
echo "✅ All services started successfully!"
echo ""
echo "🌐 Service URLs:"
echo "   API Gateway:  http://localhost:8000"
echo "   Kafka UI:     http://localhost:9000"
echo ""
echo "📋 Check service health:"
echo "   docker-compose ps"
echo ""
echo "📝 View logs:"
echo "   docker-compose logs -f [service-name]"
echo ""
echo "🛑 Stop all services:"
echo "   docker-compose down"
echo ""
