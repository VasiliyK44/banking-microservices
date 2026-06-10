#!/bin/bash
echo "Записуємо KV значення в Consul"
sleep 5

# Hazelcast адреси для logging-service
curl -s -X PUT http://localhost:8500/v1/kv/config/hazelcast/addresses \
  -d "hazelcast1:5701,hazelcast2:5701,hazelcast3:5701"

# Hazellcast cluster name
curl -s -X PUT http://localhost:8500/v1/kv/config/hazelcast/cluster-name \
  -d "dev"

# Message Queue назва
curl -s -X PUT http://localhost:8500/v1/kv/config/queue/name \
  -d "transactions-queue"
#Hazelcast адреси для queue
curl -s -X PUT http://localhost:8500/v1/kv/config/queue/hazelcast-addresses \
  -d "hazelcast1:5701,hazelcast2:5701,hazelcast3:5701"

echo "KV значення записано"
