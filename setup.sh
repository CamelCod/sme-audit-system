#!/usr/bin/env bash
# SME AI Opportunity Audit System — Setup Script
# Run: bash setup.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "╔═══════════════════════════════════════════════╗"
echo "║   SME AI Opportunity Audit System — Setup     ║"
echo "╚═══════════════════════════════════════════════╝"
echo

# ── Check Docker ──────────────────────────────────────────────────────────────
if ! command -v docker &> /dev/null; then
    echo "ERROR: Docker is required but not installed."
    echo "Install Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

if ! docker info &> /dev/null; then
    echo "ERROR: Docker daemon is not running. Start Docker and try again."
    exit 1
fi

echo "✓ Docker found and running"

# ── Check Docker Compose ────────────────────────────────────────────────────
if ! command -v docker compose &> /dev/null && ! docker-compose --version &> /dev/null; then
    echo "ERROR: Docker Compose is required but not installed."
    exit 1
fi

DOCKER_COMPOSE="docker compose"
if ! docker compose version &> /dev/null; then
    DOCKER_COMPOSE="docker-compose"
fi

echo "✓ Docker Compose found"

# ── Create .env if missing ───────────────────────────────────────────────────
if [ ! -f .env ]; then
    echo "⚠️  .env not found — creating from template..."
    cp .env.template .env
    echo "⚠️  Please edit .env and add your LLM API keys (OPENROUTER_API_KEY)"
else
    echo "✓ .env found"
fi

# ── Create storage directory ─────────────────────────────────────────────────
mkdir -p storage

# ── Start PostgreSQL first (needed for init) ────────────────────────────────
echo
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Step 1: Starting PostgreSQL and initializing database..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# Use docker-compose directly for postgres only to run init
docker compose up -d postgres

echo "Waiting for PostgreSQL to be ready..."
sleep 5

# Retry pg_isready
for i in {1..10}; do
    if docker exec sme-postgres pg_isready -U sme_admin -d sme_audit &> /dev/null; then
        echo "✓ PostgreSQL ready"
        break
    fi
    echo "  Waiting... ($i/10)"
    sleep 3
done

# ── Start remaining services ─────────────────────────────────────────────────
echo
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Step 2: Starting all services..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

docker compose up -d

echo
echo "Waiting for services to initialize..."
sleep 8

# ── Service health check ─────────────────────────────────────────────────────
echo
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Step 3: Verifying services..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

check_service() {
    local name=$1
    local url=$2
    local retries=5
    for i in {1..$retries}; do
        if curl -sf "$url" &> /dev/null; then
            echo "  ✓ $name is up"
            return 0
        fi
        echo "  ⏳ $name not ready ($i/$retries)..."
        sleep 4
    done
    echo "  ⚠️  $name may still be starting"
    return 1
}

check_service "PostgreSQL"       "http://localhost:5432"  2>/dev/null || echo "  ℹ️  PostgreSQL (DB — not HTTP)"
check_service "Landing Page"     "http://localhost:3000"
check_service "OpnForm"          "http://localhost:3010"
check_service "n8n"              "http://localhost:5678"
check_service "Directus"         "http://localhost:3020"
check_service "MinIO"            "http://localhost:3030/health" 2>/dev/null || true

echo
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Step 4: Importing n8n workflow..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

if command -v curl &> /dev/null; then
    n8n_import() {
        curl -X POST http://localhost:5678/rest/workflows \
            -H "Content-Type: application/json" \
            -u "admin:${N8N_PASSWORD:-sme_n8n_password_123}" \
            -d @"workflow/sme-lead-capture.json" 2>/dev/null && echo "  ✓ Workflow imported" || echo "  ⚠️  Could not import workflow (n8n may need initial setup)"
    }
    n8n_import
fi

echo
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Setup complete!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo
echo "Service URLs:"
echo "  🌐 Landing Page   http://localhost:3000"
echo "  📋 OpnForm       http://localhost:3010  (admin / sme_opnform_password_123)"
echo "  ⚡ n8n           http://localhost:5678  (admin / sme_n8n_password_123)"
echo "  🗄️  Directus       http://localhost:3020  (admin@sme-audit.local / sme_directus_password_123)"
echo "  📦 MinIO         http://localhost:3030  (minioadmin / sme_minio_password_123)"
echo
echo "Next steps:"
echo "  1. Edit .env and add your OPENROUTER_API_KEY"
echo "  2. In n8n (http://localhost:5678): import workflow/workflow/sme-lead-capture.json"
echo "  3. In Directus (http://localhost:3020): configure collections for leads, audit_projects, etc."
echo "  4. Run the coordinator agent:"
echo "       cd agent && python coordinator.py --project-id <uuid>"
echo "  5. Generate a report:"
echo "       cd reports && python generate_report.py --project-id <uuid>"
echo
echo "To stop all services: docker compose down"
echo "To view logs: docker compose logs -f [service-name]"