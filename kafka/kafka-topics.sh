#!/bin/bash
# Kafka Topics Initialization Script
# This script creates all required topics for the learning platform

KAFKA_BOOTSTRAP_SERVERS="kafka-1:9092"
REPLICATION_FACTOR=2
PARTITIONS=3

echo "Waiting for Kafka to be ready..."
sleep 30

echo "Creating Kafka topics..."

# Document-related topics
kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic document.uploaded \
  --config retention.ms=604800000 \
  --if-not-exists

kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic document.processed \
  --config retention.ms=604800000 \
  --if-not-exists

kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic notes.generated \
  --config retention.ms=604800000 \
  --if-not-exists

# Quiz-related topics
kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic quiz.requested \
  --config retention.ms=604800000 \
  --if-not-exists

kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic quiz.generated \
  --config retention.ms=604800000 \
  --if-not-exists

# Audio transcription topics
kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic audio.transcription.requested \
  --config retention.ms=604800000 \
  --if-not-exists

kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic audio.transcription.completed \
  --config retention.ms=604800000 \
  --if-not-exists

# Audio generation topics
kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic audio.generation.requested \
  --config retention.ms=604800000 \
  --if-not-exists

kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic audio.generation.completed \
  --config retention.ms=604800000 \
  --if-not-exists

# Chat topics
kafka-topics.sh --create \
  --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS \
  --replication-factor $REPLICATION_FACTOR \
  --partitions $PARTITIONS \
  --topic chat.message \
  --config retention.ms=2592000000 \
  --if-not-exists

echo "Listing all topics:"
kafka-topics.sh --list --bootstrap-server $KAFKA_BOOTSTRAP_SERVERS

echo "Topic creation completed!"
