#!/bin/bash
set -e

echo "Setting up server environment..."

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt

# Generate gRPC code into current directory
python -m grpc_tools.protoc \
    -I. \
    --python_out=. \
    --grpc_python_out=. \
    todo.proto

echo "Server setup complete. Run with: source venv/bin/activate && python server.py"
