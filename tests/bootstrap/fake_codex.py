#!/usr/bin/env python3
"""Stand-in Codex CLI for tests. It never contacts OpenAI.

Copy this file into an empty directory and make it executable. A scenario.json
beside it sets the behavior for each started process, and every message the
client sends is appended to received.jsonl in the same directory.
"""

import json
import os
from pathlib import Path
import sys
import threading
import time


HERE = Path(__file__).resolve().parent
SCENARIO = HERE / "scenario.json"
RECEIVED = HERE / "received.jsonl"
DEFAULTS = {
    "version": "0.179.0", "models": 3, "login": "complete", "login_delay": 0.3,
    "stall": None, "exit_on": None, "server_request": False, "config_warning": False,
}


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
        if result is None:
            send({"id": message["id"], "error": {"code": -32600, "message": f"unknown method {method}"}})
        else:
            send({"id": message["id"], "result": result})


if __name__ == "__main__":
    main()
