#!/bin/bash
# ═══════════════════════════════════════════════════════
# StartWorkbench — The Workbench local launcher
# Double-click this file to start everything.
# ═══════════════════════════════════════════════════════

cd "$(dirname "$0")"

PORT=8765
URL="http://localhost:$PORT/TheWorkbench.html"

echo ""
echo "  ✦ The Workbench — Local Launcher"
echo "  ─────────────────────────────────────"

# ── 1. Start Ollama if not already running ──
if pgrep -x "ollama" > /dev/null; then
  echo "  ⬡ Ollama already running"
else
  echo "  ⬡ Starting Ollama..."
  export OLLAMA_ORIGINS="http://localhost:$PORT,http://127.0.0.1:$PORT,file://*"
  ollama serve > /tmp/ollama_workbench.log 2>&1 &
  sleep 3
  echo "  ⬡ Ollama started"
fi

# ── 2. Check which models are available ──
echo ""
echo "  ⬡ Installed models:"
MODELS=$(ollama list 2>/dev/null)
echo "$MODELS" | grep -E "mistral|qwen|deepseek" | while read line; do
  echo "    · $line"
done

echo "$MODELS" | grep -q "mistral"    || echo "  ⚠  Mistral missing   → ollama pull mistral"
echo "$MODELS" | grep -q "qwen2.5"   || echo "  ⚠  Qwen2.5 missing   → ollama pull qwen2.5"
echo "$MODELS" | grep -q "deepseek"  || echo "  ⚠  DeepSeek missing  → ollama pull deepseek-r1"

# ── 3. Kill any existing server on our port ──
lsof -ti:$PORT | xargs kill -9 2>/dev/null
sleep 0.5

# ── 4. Start Workbench server (static files + Atlassian proxy) ──
echo ""
echo "  ◌ Starting Workbench server on port $PORT..."
echo "    (includes /atl-proxy → Atlassian, bypasses CORS)"
python3 WorkbenchProxy.py $PORT > /tmp/workbench_server.log 2>&1 &
SERVER_PID=$!
sleep 1

# Verify server started
if ! lsof -ti:$PORT > /dev/null 2>&1; then
  echo "  ✗ Server failed to start — check /tmp/workbench_server.log"
  cat /tmp/workbench_server.log
  exit 1
fi

# ── 5. Open browser ──
open "$URL"
echo "  ✓ Workbench open at $URL"
echo ""
echo "  Press Ctrl+C to stop."
echo ""

cleanup() {
  echo "  Stopping..."
  kill $SERVER_PID 2>/dev/null
  lsof -ti:$PORT | xargs kill -9 2>/dev/null
  exit 0
}
trap cleanup INT TERM
wait $SERVER_PID
