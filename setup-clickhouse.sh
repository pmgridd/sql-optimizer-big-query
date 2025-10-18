#!/bin/bash
set -e

ORDERS_TARGET=${1:-200000}

echo "=== Setting up ClickHouse with TPC-H data ==="
echo "Orders target: $ORDERS_TARGET"

# Generate TPC-H data
echo ""
echo "Step 1: Generating TPC-H data..."
python data/gen_tables.py --orders "$ORDERS_TARGET"

# Start ClickHouse
echo ""
echo "Step 2: Starting ClickHouse..."
docker-compose up -d

# Wait for ClickHouse to be ready
echo ""
echo "Step 3: Waiting for ClickHouse to be ready..."
sleep 5

MAX_RETRIES=30
RETRY_COUNT=0
until docker exec clickhouse-local clickhouse-client --query "SELECT 1" > /dev/null 2>&1; do
    RETRY_COUNT=$((RETRY_COUNT + 1))
    if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
        echo "ERROR: ClickHouse failed to start after $MAX_RETRIES attempts"
        exit 1
    fi
    echo "Waiting for ClickHouse to start... ($RETRY_COUNT/$MAX_RETRIES)"
    sleep 2
done

echo "ClickHouse is ready!"

# Load data into ClickHouse
echo ""
echo "Step 4: Loading data into ClickHouse..."

for table in orders lineitem customer part; do
    echo "Loading $table..."
    docker exec -i clickhouse-local clickhouse-client --query \
        "INSERT INTO $table FORMAT CSVWithNames" < "data/$table.csv"

    # Show row count
    count=$(docker exec clickhouse-local clickhouse-client --query \
        "SELECT COUNT(*) FROM $table")
    echo "  $table: $count rows loaded"
done

echo ""
echo "=== Setup complete! ==="
echo ""