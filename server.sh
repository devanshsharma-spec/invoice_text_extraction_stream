#!/bin/bash

APP_DIR="/root/invoice_text_extraction"
APP_MODULE="api:app"
HOST="0.0.0.0"
PORT=8002
PID_FILE="$APP_DIR/uvicorn.pid"
LOG_FILE="$APP_DIR/uvicorn.log"
VENV_UVICORN="$APP_DIR/venv/bin/python"

start() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "Server is already running (PID: $(cat "$PID_FILE"))"
        return 1
    fi
    echo "Starting server on $HOST:$PORT ..."
    cd "$APP_DIR" || exit 1
    nohup "$VENV_UVICORN" -m uvicorn "$APP_MODULE" --host "$HOST" --port "$PORT" > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 1
    echo "192.46.214.225"
    if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "Server started (PID: $(cat "$PID_FILE"))"
        echo "Logs: $LOG_FILE"
    else
        echo "Server failed to start. Check $LOG_FILE"
        rm -f "$PID_FILE"
        return 1
    fi
}

stop() {
    if [ ! -f "$PID_FILE" ]; then
        echo "PID file not found. Server may not be running."
        return 1
    fi
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "Stopping server (PID: $PID) ..."
        kill "$PID"
        sleep 2
        if kill -0 "$PID" 2>/dev/null; then
            echo "Force killing ..."
            kill -9 "$PID"
        fi
        echo "Server stopped."
    else
        echo "Process $PID is not running."
    fi
    rm -f "$PID_FILE"
}

status() {
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        echo "Server is running (PID: $(cat "$PID_FILE")) on $HOST:$PORT"
    else
        echo "Server is not running."
        rm -f "$PID_FILE" 2>/dev/null
    fi
}

logs() {
    if [ -f "$LOG_FILE" ]; then
        tail -f "$LOG_FILE"
    else
        echo "No log file found at $LOG_FILE"
    fi
}

case "$1" in
    start)   start ;;
    stop)    stop ;;
    restart) stop; sleep 1; start ;;
    status)  status ;;
    logs)    logs ;;
    *)
        echo "Usage: server.sh {start|stop|restart|status|logs}"
        exit 1
        ;;
esac
