"""Deterministic app-server process fixture; never calls Codex or a website."""

import json
import subprocess
import sys
import threading
import time


scenario = sys.argv[1] if len(sys.argv) > 1 else "normal"
write_lock = threading.Lock()
first_echo = None


def send(message):
    with write_lock:
        print(json.dumps(message), flush=True)


def notify(method, **params):
    send({"method": method, "params": {"threadId": "thread-1", "turnId": "turn-1", **params}})


def finish():
    notify("item/started", item={"id": "tool-1", "type": "mcpToolCall", "server": "call2cart",
                                "tool": "browser_navigate", "status": "inProgress", "arguments": {"secret": "DO_NOT_EXPOSE"}})
    # Duplicate and unrelated events must not produce duplicate/public activities.
    notify("item/started", item={"id": "tool-1", "type": "mcpToolCall", "server": "call2cart",
                                "tool": "browser_navigate", "status": "inProgress"})
    notify("item/completed", threadId="other-thread", item={"id": "wrong", "type": "agentMessage",
                                                              "phase": "final_answer", "text": "WRONG_THREAD"})
    notify("item/completed", item={"id": "comment", "type": "agentMessage", "phase": "commentary", "text": "DO_NOT_EXPOSE"})
    if scenario == "with_child":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        notify("fixture/child", pid=child.pid)
    if scenario in {"turn_hang", "interrupt_hang", "with_child"}:
        return
    time.sleep(0.08)
    notify("item/completed", item={"id": "tool-1", "type": "mcpToolCall", "server": "call2cart",
                                  "tool": "browser_navigate", "status": "failed" if scenario == "tool_error" else "completed",
                                  "durationMs": 80, "result": {"content": "DO_NOT_EXPOSE"}})
    notify("thread/tokenUsage/updated", tokenUsage={"total": {"inputTokens": 12, "outputTokens": 4}})
    if scenario == "turn_error":
        notify("turn/completed", turn={"id": "turn-1", "status": "failed", "error": {"message": "SECRET_ERROR"}})
    else:
        notify("item/completed", item={"id": "answer-1", "type": "agentMessage", "phase": "final_answer", "text": "Resposta simulada pública."})
        notify("turn/completed", turn={"id": "turn-1", "status": "completed"})


for line in sys.stdin:
    request = json.loads(line)
    method, params = request.get("method"), request.get("params", {})
    if "id" not in request:
        continue
    request_id = request["id"]
    if method == "initialize" and scenario == "handshake_hang":
        continue
    if method == "initialize" and scenario == "protocol_error":
        send({"id": request_id, "error": {"code": -32600, "message": "SECRET_ERROR"}})
        continue
    if method == "initialize" and scenario == "crash":
        sys.exit(0)  # Exit code zero is still a failed task, without turn/completed.
    if method == "echo/first":
        first_echo = request_id
        continue
    if method == "echo/second":
        send({"id": request_id, "result": {"value": "second"}})
        send({"id": first_echo, "result": {"value": "first"}})
        continue
    if method == "account/read":
        result = {"account": {"type": "apiKey" if scenario == "wrong_auth" else "chatgpt"}}
    elif method == "config/read":
        result = {"config": {"mcp_servers": {"external": {"command": "unused"}}}}
    elif method == "thread/start":
        assert params["config"]["mcp_servers.external.enabled"] is False
        assert params["config"]["features.shell_tool"] is False
        assert params["config"]["features.multi_agent"] is False
        assert params["ephemeral"] is True
        result = {"thread": {"id": "thread-1"}, "model": "fixture", "sandbox": {"type": "readOnly", "networkAccess": False},
                  "approvalsReviewer": "auto_review"}
    elif method == "mcpServerStatus/list":
        names = ["browser_navigate", "browser_snapshot", "browser_click", "browser_type"]
        if scenario == "unsafe_catalog":
            names.append("browser_evaluate")
        result = {"data": [{"name": "call2cart", "tools": {name: {} for name in names}}], "nextCursor": None}
    elif method == "turn/start":
        result = {"turn": {"id": "turn-1", "status": "inProgress"}}
    elif method == "turn/interrupt":
        if scenario == "interrupt_hang":
            continue
        send({"id": request_id, "result": {}})
        notify("turn/completed", turn={"id": "turn-1", "status": "interrupted"})
        continue
    elif method == "mcpServer/tool/call":
        assert params["tool"] == "browser_close"
        result = {"isError": False}
    elif method == "thread/unsubscribe":
        send({"id": request_id, "result": {"status": "unsubscribed"}})
        notify("thread/closed")
        continue
    else:
        result = {}
    send({"id": request_id, "result": result})
    if method == "turn/start":
        notify("turn/started", turn={"id": "turn-1", "status": "inProgress"})
        threading.Thread(target=finish, daemon=True).start()
