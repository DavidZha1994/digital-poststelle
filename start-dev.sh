#!/bin/bash

set -e

# Cross-platform dev starter for macOS/Linux without gnome-terminal
# Usage:
#   CONDA_ENV=DP ./start-dev.sh
#   (override CONDA_ENV if your env name differs)

OS="$(uname -s)"
CONDA_ENV="${CONDA_ENV:-DP}"

# Initialize conda in this shell
if command -v conda >/dev/null 2>&1; then
  eval "$(conda shell.bash hook)"
else
  echo "conda not found. Please install Miniconda/Anaconda first." >&2
  exit 1
fi

# Activate target environment
if ! conda activate "$CONDA_ENV"; then
  echo "Failed to activate conda env '$CONDA_ENV'. Set CONDA_ENV to your env name." >&2
  exit 1
fi

# Prefer MPS on macOS if available; otherwise fall back inside app
if [ "$OS" = "Darwin" ]; then
  export RUNTIME_ENV=${RUNTIME_ENV:-mps}
else
  export RUNTIME_ENV=${RUNTIME_ENV:-cpu}
fi

# Start API server in background
cd Code
if [ ! -f "dp_api_new.py" ]; then
  echo "dp_api_new.py not found in Code/" >&2
  exit 1
fi
echo "Starting API server (env=dev)..."
PYTHONUNBUFFERED=1 nohup python -u dp_api_new.py --env dev > ../api.log 2>&1 &
API_PID=$!
echo $API_PID > ../api.pid
cd ..

# Start Outlook Addin dev server in background
cd "Outlook Addin"
echo "Installing npm dependencies..."
npm install
echo "Starting Outlook Addin dev server..."
nohup npm run dev-server > ../addin.log 2>&1 &
ADDIN_PID=$!
echo $ADDIN_PID > ../addin.pid
cd ..

echo "API PID: $API_PID (logs: api.log)"
echo "Addin PID: $ADDIN_PID (logs: addin.log)"
echo "To stop: kill \$(cat api.pid) ; kill \$(cat addin.pid)"

# Keep script running and stream backend logs in real-time
cleanup() {
  echo "\nStopping background processes..."
  if [ -f api.pid ]; then kill "$(cat api.pid)" 2>/dev/null || true; fi
  if [ -f addin.pid ]; then kill "$(cat addin.pid)" 2>/dev/null || true; fi
}
trap cleanup INT TERM

echo "\nStreaming API logs (Ctrl+C to stop):"
tail -n +1 -F api.log