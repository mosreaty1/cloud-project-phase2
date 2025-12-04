"""
Kafka Producer and Consumer Utilities
Provides standardized Kafka integration for all services
"""
import json
import logging
from typing import Callable, Dict, Any, Optional
from datetime import datetime
import uuid
from confluent_kafka import Producer, Consumer, KafkaError
from confluent_kafka.admin import AdminClient, NewTopic

logger = logging.getLogger(__name__)


class KafkaProducerClient:
    """Kafka producer with standard event envelope"""

    def __init__(self, bootstrap_servers: str, service_name: str):
        self.service_name = service_name
        self.producer = Producer({
            'bootstrap.servers': bootstrap_servers,
            'acks': 'all',
            'retries': 3,
            'max.in.flight.requests.per.connection': 1,
            'enable.idempotence': True,
            'compression.type': 'snappy'
        })

    def produce_event(
        self,
        topic: str,
        event_type: str,
        payload: Dict[str, Any],
        user_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
        key: Optional[str] = None
    ):
        """
        Produce a standardized event to Kafka

        Args:
            topic: Kafka topic name
            event_type: Type of event (e.g., 'document.processed')
            payload: Event-specific data
            user_id: User identifier
            correlation_id: Request tracking ID
            key: Partition key (optional)
        """
        event = {
            "event_id": str(uuid.uuid4()),
            "event_type": event_type,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "version": "1.0",
            "source_service": self.service_name,
            "correlation_id": correlation_id or str(uuid.uuid4()),
            "user_id": user_id,
            "payload": payload
        }

        try:
            self.producer.produce(
                topic=topic,
                key=key.encode('utf-8') if key else None,
                value=json.dumps(event).encode('utf-8'),
                callback=self._delivery_callback
            )
            self.producer.poll(0)
            logger.info(f"Produced event {event_type} to topic {topic}")
        except Exception as e:
            logger.error(f"Failed to produce event to {topic}: {str(e)}")
            raise

    def _delivery_callback(self, err, msg):
        """Callback for message delivery reports"""
        if err:
            logger.error(f"Message delivery failed: {err}")
        else:
            logger.debug(f"Message delivered to {msg.topic()} [{msg.partition()}]")

    def flush(self, timeout: int = 10):
        """Wait for all messages to be delivered"""
        self.producer.flush(timeout)

    def close(self):
        """Close the producer"""
        self.producer.flush()


class KafkaConsumerClient:
    """Kafka consumer with automatic deserialization and error handling"""

    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str,
        topics: list,
        auto_offset_reset: str = 'earliest'
    ):
        self.consumer = Consumer({
            'bootstrap.servers': bootstrap_servers,
            'group.id': group_id,
            'auto.offset.reset': auto_offset_reset,
            'enable.auto.commit': False,
            'max.poll.interval.ms': 300000,
            'session.timeout.ms': 30000
        })
        self.consumer.subscribe(topics)
        logger.info(f"Consumer subscribed to topics: {topics}")

    def consume_messages(self, handler: Callable[[Dict[str, Any]], None], timeout: float = 1.0):
        """
        Consume messages and process with handler function

        Args:
            handler: Function to process each message
            timeout: Poll timeout in seconds
        """
        try:
            while True:
                msg = self.consumer.poll(timeout=timeout)

                if msg is None:
                    continue

                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        logger.debug('Reached end of partition')
                    else:
                        logger.error(f'Consumer error: {msg.error()}')
                    continue

                try:
                    # Deserialize message
                    event = json.loads(msg.value().decode('utf-8'))
                    logger.info(f"Received event: {event.get('event_type')} from {event.get('source_service')}")

                    # Process message
                    handler(event)

                    # Commit offset after successful processing
                    self.consumer.commit(message=msg)

                except json.JSONDecodeError as e:
                    logger.error(f"Failed to decode message: {str(e)}")
                except Exception as e:
                    logger.error(f"Error processing message: {str(e)}")
                    # Don't commit on error - message will be reprocessed

        except KeyboardInterrupt:
            logger.info("Consumer interrupted")
        finally:
            self.close()

    def close(self):
        """Close the consumer"""
        self.consumer.close()


def create_topics_if_not_exist(bootstrap_servers: str, topics: list):
    """
    Create Kafka topics if they don't exist

    Args:
        bootstrap_servers: Kafka bootstrap servers
        topics: List of topic names
    """
    admin_client = AdminClient({'bootstrap.servers': bootstrap_servers})

    new_topics = [
        NewTopic(
            topic,
            num_partitions=3,
            replication_factor=2,
            config={'retention.ms': '604800000'}  # 7 days
        )
        for topic in topics
    ]

    fs = admin_client.create_topics(new_topics)

    for topic, f in fs.items():
        try:
            f.result()
            logger.info(f"Topic {topic} created")
        except Exception as e:
            if 'already exists' in str(e):
                logger.info(f"Topic {topic} already exists")
            else:
                logger.error(f"Failed to create topic {topic}: {str(e)}")
