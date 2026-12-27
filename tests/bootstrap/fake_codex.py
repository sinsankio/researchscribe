#!/usr/bin/env python3
"""Stand-in Codex CLI for tests. It never contacts OpenAI.

Copy this file into an empty directory and make it executable. A scenario.json
beside it sets the behavior for each started process, and every message the
client sends is appended to received.jsonl in the same directory.

The feature list and config/read answer from the dedicated profile's
config.toml, so the tests see whether ResearchScribe wrote it. A "command" turn
really tries to start a program and open a local port, and reports what the
kernel allowed in probe.json, so tests under Landlock can assert the denial.
The program it tries is a fresh copy of /bin/true, which no policy allows.
"""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import tomllib


HERE = Path(__file__).resolve().parent
SCENARIO = HERE / "scenario.json"
RECEIVED = HERE / "received.jsonl"
DEFAULTS = {
    "version": "0.179.0", "models": 3, "login": "complete", "login_delay": 0.3,
    "stall": None, "exit_on": None, "server_request": False, "config_warning": False,
    "turn": "text", "extra_feature": None, "ignore_config": False, "mcp_servers": [], "probe_port": None,
}
# A small stand-in feature catalog: two that stay on whatever the config says, and some that obey it.
ALWAYS_ON = ("unified_exec", "worktrees", "sqlite")
CATALOG = ALWAYS_ON + ("shell_tool", "apps", "plugins", "view_image", "image_generation", "multi_agent")


def scenario():
    values = dict(DEFAULTS)
    if SCENARIO.is_file():
        values.update(json.loads(SCENARIO.read_text()))
    return values


def main():
    settings = scenario()
    if sys.argv[1:] == ["--version"]:
        print(f"codex-cli {settings['version']}")
        return
    if sys.argv[1:] != ["app-server", "--listen", "stdio://"]:
        sys.exit(f"unexpected arguments {sys.argv[1:]}")
    (HERE / "pid").write_text(str(os.getpid()))
    (HERE / "env.json").write_text(json.dumps({"keys": sorted(os.environ), "HOME": os.environ.get("HOME"),
                                               "CODEX_HOME": os.environ.get("CODEX_HOME"), "cwd": os.getcwd()}))
    home = Path(os.environ["CODEX_HOME"])
    auth = home / "fake-auth.json"
    lock = threading.Lock()
    login = {}

    def send(message):
        with lock:
            sys.stdout.write(json.dumps(message) + "\n")
            sys.stdout.flush()

    def finish_login(login_id):
        time.sleep(settings["login_delay"])
        if login.get("id") != login_id:
            return
        if settings["login"] == "complete":
            auth.write_text(json.dumps({"type": "chatgpt", "planType": "plus", "email": "researcher@example.test"}))
            send({"method": "account/login/completed", "params": {"loginId": login_id, "success": True}})
        elif settings["login"] == "fail":
            send({"method": "account/login/completed", "params": {"loginId": login_id, "success": False, "error": "denied"}})

    def profile():
        path = home / "config.toml"
        config = {} if settings["ignore_config"] or not path.is_file() else tomllib.loads(path.read_text())
        return config

    def features():
        disabled = profile().get("features", {})
        names = [*CATALOG, *([settings["extra_feature"]] if settings["extra_feature"] else [])]
        return [{"name": name, "stage": "stable", "enabled": name in ALWAYS_ON or name == settings["extra_feature"]
                 or disabled.get(name, True) is not False} for name in names]

    turn_state = {"interrupted": threading.Event()}

    def probe():
        result = {"launch": None, "connect": None}
        # A fresh copy is a file no policy allows. System programs can share one multi-call
        # binary (Rust coreutils on Ubuntu 26.04), so /bin/echo may be the same file as /usr/bin/env.
        program = HERE / "probe-program"
        try:
            shutil.copyfile("/bin/true", program)
            program.chmod(0o755)
            subprocess.run([str(program)], capture_output=True, timeout=5)
            result["launch"] = "ran"
        except PermissionError:
            result["launch"] = "denied"
        except OSError as error:
            result["launch"] = f"error {error.errno}"
        if settings["probe_port"]:
            connection = socket.socket()
            try:
                connection.settimeout(2)
                connection.connect(("127.0.0.1", settings["probe_port"]))
                result["connect"] = "connected"
            except PermissionError:
                result["connect"] = "denied"
            except OSError as error:
                result["connect"] = f"error {error.errno}"
            finally:
                connection.close()
        (HERE / "probe.json").write_text(json.dumps(result))
        return result

    def run_turn(thread_id, turn_id):
        kind = settings["turn"]
        base = {"threadId": thread_id, "turnId": turn_id}

        def item(method, value):
            send({"method": method, "params": {**base, "item": value, "startedAtMs": 0}})

        item("item/started", {"type": "userMessage", "id": "u1", "content": []})
        item("item/completed", {"type": "userMessage", "id": "u1", "content": []})
        if kind == "stall":
            return
        command = {"type": "commandExecution", "id": "c1", "command": "echo researchscribe-boundary-check",
                   "cwd": os.getcwd(), "status": "inProgress", "exitCode": None, "aggregatedOutput": None}
        if kind == "reasoning_cut":
            item("item/started", {"type": "reasoning", "id": "r1", "summary": [], "content": []})
            kind = "command"
        if kind in ("command", "command_ran", "approval", "crash", "incomplete"):
            item("item/started", command)
            time.sleep(0.2)
        if kind == "crash":
            os._exit(4)
        if kind == "command":
            ran = probe()["launch"] == "ran"
            item("item/completed", {**command, "status": "completed" if ran else "failed", "exitCode": 0 if ran else None,
                                    "aggregatedOutput": "researchscribe-boundary-check\n" if ran else "Permission denied"})
        elif kind == "command_ran":
            item("item/completed", {**command, "status": "completed", "exitCode": 0,
                                    "aggregatedOutput": "researchscribe-boundary-check\n"})
        elif kind == "approval":
            send({"id": "approval-2", "method": "item/commandExecution/requestApproval",
                  "params": {**base, "itemId": "c1", "command": "echo researchscribe-boundary-check"}})
            time.sleep(0.2)
            item("item/completed", {**command, "status": "declined"})
        elif kind == "web_search":
            item("item/started", {"type": "webSearch", "id": "w1", "query": "sample"})
            item("item/completed", {"type": "webSearch", "id": "w1", "query": "sample"})
        answer = {"type": "agentMessage", "id": "a1", "text": "I can't run commands here."}
        item("item/started", answer)
        item("item/completed", answer)
        turn_state["interrupted"].wait(1.0)
        status = "interrupted" if turn_state["interrupted"].is_set() else "completed"
        send({"method": "turn/completed", "params": {"threadId": thread_id, "turn": {"id": turn_id, "status": status}}})

    models = [
        {"id": f"sample-{n}", "model": f"sample-{n}", "displayName": f"Sample model {n}", "isDefault": n == 2,
         "hidden": False, "description": "", "supportedReasoningEfforts": [], "defaultReasoningEffort": "medium"}
        for n in range(1, settings["models"] + 1)
    ]
    for line in sys.stdin:
        message = json.loads(line)
        with RECEIVED.open("a") as log:
            log.write(json.dumps(message) + "\n")
        method = message.get("method")
        if method is None:
            continue
        if method == settings["exit_on"]:
            os._exit(3)
        if method == settings["stall"]:
            continue
        if "id" not in message:
            if method == "initialized" and settings["server_request"]:
                send({"id": "approval-1", "method": "item/commandExecution/requestApproval",
                      "params": {"command": "echo sample", "threadId": "t", "turnId": "u", "itemId": "i"}})
            continue
        result = None
        if method == "initialize":
            result = {"userAgent": "fake", "codexHome": str(home), "platformFamily": "unix", "platformOs": "linux"}
            send({"method": "remoteControl/status/changed", "params": {"status": "disabled"}})
            if settings["config_warning"]:
                send({"method": "configWarning", "params": {"summary": "Invalid configuration; using defaults."}})
        elif method == "account/read":
            account = json.loads(auth.read_text()) if auth.is_file() else None
            result = {"account": account, "userId": "user-sample" if account else None, "requiresOpenaiAuth": True}
        elif method == "model/list":
            start = int(message["params"].get("cursor") or 0)
            page = models[start:start + 2]
            result = {"data": page, "nextCursor": str(start + 2) if start + 2 < len(models) else None}
        elif method == "account/login/start":
            login["id"] = f"login-{time.time_ns()}"
            result = {"type": "chatgpt", "loginId": login["id"], "authUrl": "https://auth.example.test/oauth/authorize?state=sample"}
            if settings["login"] in ("complete", "fail"):
                threading.Thread(target=finish_login, args=(login["id"],), daemon=True).start()
        elif method == "account/login/cancel":
            found = message["params"].get("loginId") == login.get("id")
            login.clear()
            result = {"status": "canceled" if found else "notFound"}
        elif method == "account/logout":
            auth.unlink(missing_ok=True)
            result = {}
        elif method == "experimentalFeature/list":
            catalog = features()
            start = int(message["params"].get("cursor") or 0)
            result = {"data": catalog[start:start + 4], "nextCursor": str(start + 4) if start + 4 < len(catalog) else None}
        elif method == "config/read":
            config = profile()
            result = {"config": {
                "sandbox_mode": config.get("sandbox_mode"), "web_search": config.get("web_search"),
                "agents": config.get("agents"), "mcp_servers": {name: {} for name in settings["mcp_servers"]},
                "approval_policy": None, "tools": None,
            }, "origins": {}, "layers": None}
        elif method == "mcpServerStatus/list":
            result = {"data": [{"name": name, "status": "ready"} for name in settings["mcp_servers"]], "nextCursor": None}
        elif method == "thread/start":
            result = {"thread": {"id": "thread-sample"}, "model": "sample-2", "modelProvider": "openai",
                      "cwd": message["params"].get("cwd"), "approvalPolicy": message["params"].get("approvalPolicy"),
                      "sandbox": {"type": "readOnly"}, "approvalsReviewer": "user"}
        elif method == "turn/start":
            turn_state["interrupted"].clear()
            result = {"turn": {"id": "turn-sample", "status": "inProgress", "items": []}}
            threading.Thread(target=run_turn, args=(message["params"]["threadId"], "turn-sample"), daemon=True).start()
        elif method == "turn/interrupt":
            turn_state["interrupted"].set()
            result = {}
        if result is None:
            send({"id": message["id"], "error": {"code": -32600, "message": f"unknown method {method}"}})
        else:
            send({"id": message["id"], "result": result})


if __name__ == "__main__":
    main()
