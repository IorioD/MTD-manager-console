#!/bin/bash
# Script per testare l'API dopo il deploy

API_URL="http://localhost:8080"

echo "=== TEST 1: Health Check ==="
curl -s $API_URL/health | python3 -m json.tool

echo ""
echo "=== TEST 2: Alert Delete Bash History ==="
curl -s -X POST $API_URL/predict \
  -H "Content-Type: application/json" \
  -d '{
    "rule": "Delete Bash History",
    "priority": "Warning",
    "tags": ["mitre_defense_evasion", "process"],
    "output_fields": {
      "proc.name": "bash",
      "proc.cmdline": "bash -c rm ~/.bash_history",
      "k8s.ns.name": "attack"
    }
  }' | python3 -m json.tool

echo ""
echo "=== TEST 3: Alert Write below etc ==="
curl -s -X POST $API_URL/predict \
  -H "Content-Type: application/json" \
  -d '{
    "rule": "Write below etc",
    "priority": "Error",
    "tags": ["mitre_persistence", "filesystem"],
    "output_fields": {
      "proc.name": "dpkg",
      "proc.cmdline": "dpkg -i malicious.deb",
      "k8s.ns.name": "attack"
    }
  }' | python3 -m json.tool

echo ""
echo "=== TEST 4: Alert Read sensitive file ==="
curl -s -X POST $API_URL/predict \
  -H "Content-Type: application/json" \
  -d '{
    "rule": "Read sensitive file untrusted",
    "priority": "Warning",
    "tags": ["mitre_credential_access", "filesystem"],
    "output_fields": {
      "proc.name": "cat",
      "proc.cmdline": "cat /etc/shadow",
      "k8s.ns.name": "attack"
    }
  }' | python3 -m json.tool
