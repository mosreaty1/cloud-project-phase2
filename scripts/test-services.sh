#!/bin/bash
# Test all services are running and healthy

set -e

echo "🧪 Testing Cloud-Based Learning Platform Services..."
echo ""

# Function to check service health
check_service() {
    local name=$1
    local url=$2

    echo -n "Testing $name... "

    if curl -s -f "$url" > /dev/null 2>&1; then
        echo "✅ OK"
        return 0
    else
        echo "❌ FAILED"
        return 1
    fi
}

# Check all services
check_service "API Gateway" "http://localhost:8000/health"
check_service "TTS Service" "http://localhost:8001/health"
check_service "STT Service" "http://localhost:8002/health"
check_service "Chat Service" "http://localhost:8003/health"
check_service "Document Reader" "http://localhost:8004/health"
check_service "Quiz Service" "http://localhost:8005/health"
check_service "Kafka UI" "http://localhost:9000"

echo ""
echo "🔍 Testing Authentication..."

# Test authentication
REGISTER_RESPONSE=$(curl -s -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser_'$(date +%s)'",
    "password": "testpass123",
    "email": "test@example.com"
  }')

if echo "$REGISTER_RESPONSE" | grep -q "access_token"; then
    echo "✅ Authentication working"

    # Extract token
    TOKEN=$(echo "$REGISTER_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

    echo ""
    echo "🔍 Testing TTS Service..."

    # Test TTS
    TTS_RESPONSE=$(curl -s -X POST http://localhost:8000/api/tts/synthesize \
      -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" \
      -d '{
        "text": "Hello, this is a test",
        "language": "en"
      }')

    if echo "$TTS_RESPONSE" | grep -q "audio_id"; then
        echo "✅ TTS Service working"
    else
        echo "❌ TTS Service failed"
    fi

    echo ""
    echo "🔍 Testing Chat Service..."

    # Test Chat
    CHAT_RESPONSE=$(curl -s -X POST http://localhost:8000/api/chat/message \
      -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" \
      -d '{
        "message": "Hello"
      }')

    if echo "$CHAT_RESPONSE" | grep -q "conversation_id"; then
        echo "✅ Chat Service working"
    else
        echo "❌ Chat Service failed"
    fi

else
    echo "❌ Authentication failed"
fi

echo ""
echo "✅ All tests completed!"
