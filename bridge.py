#!/usr/bin/env python3
"""Muse to WeChat bridge via Tencent iLink Bot API.

Based on the Tencent openclaw-weixin protocol:
  https://github.com/tencent/openclaw-weixin/blob/HEAD/docs/protocol_zh_CN.md
Client version 3.0.0-beta-1, ilink_appid "bot", bot_type 3.
QR login only. Tokens are stored only in auth.json (mode 0600) in this
directory. Never print a bot token or a QR value to stdout.
Usage:
  python3 bridge.py qr     # request a QR code, save qr.png + qr.json
  python3 bridge.py poll   # poll QR status until confirmed/expired
  python3 bridge.py status # print current login state (no secrets)
"""
import base64
import json
import os
import random
import sys
import time
import urllib.request
import urllib.error

BASE = "https://ilinkai.weixin.qq.com"
DIR = os.path.dirname(os.path.abspath(__file__))
QR_JSON = os.path.join(DIR, "qr.json")
QR_PNG = os.path.join(DIR, "qr.png")
AUTH_JSON = os.path.join(DIR, "auth.json")
STATUS_JSON = os.path.join(DIR, "login_status.json")
# channel_version first three segments must be the openclaw-weixin version.
CHANNEL_VERSION = "3.0.0-beta-1/muse-1.0"
CLIENT_VERSION = (3 << 16) | (0 << 8) | 0  # 3.0.0 -> 196608


def _uin():
    return base64.b64encode(str(random.getrandbits(32)).encode()).decode()


def _common_headers():
    return {
        "iLink-App-Id": "bot",
        "iLink-App-ClientVersion": str(CLIENT_VERSION),
    }


def _post(path, body, token=None, timeout=15):
    headers = {
        "Content-Type": "application/json",
        "AuthorizationType": "ilink_bot_token",
        "X-WECHAT-UIN": _uin(),
        **_common_headers(),
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _get(path, timeout=35):
    req = urllib.request.Request(BASE + path, headers=_common_headers(), method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _load_auth_tokens():
    try:
        with open(AUTH_JSON) as f:
            a = json.load(f)
        t = a.get("bot_token")
        return [t] if t else []
    except Exception:
        return []


def _write_json(path, data, mode=0o600):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    os.chmod(path, mode)


def get_qr():
    body = {"local_token_list": _load_auth_tokens()}
    resp = _post("/ilink/bot/get_bot_qrcode?bot_type=3", body, timeout=15)
    qrcode = resp.get("qrcode")
    img = resp.get("qrcode_img_content")
    if not qrcode or not img:
        print("QR request failed: missing qrcode fields")
        print(json.dumps({k: v for k, v in resp.items() if k != "qrcode"}, indent=2)[:500])
        return 1
    _write_json(QR_JSON, {"qrcode": qrcode, "qrcode_img_content": img, "fetched_at": int(time.time())})
    # The official client does NOT download qrcode_img_content as an image.
    # It is a URL (a WeChat liteapp link) and the client renders a QR code
    # that encodes that URL, which the user scans with WeChat Scan.
    # See openclaw-weixin src/auth/login-qr.ts displayQRCode().
    try:
        import qrcode
    except ImportError:
        print("qrcode module missing. Run: python3 -m venv .venv && .venv/bin/pip install qrcode")
        return 1
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(img)
    qr.make(fit=True)
    qr.make_image(fill_color="black", back_color="white").save(QR_PNG)
    print(f"QR image saved: {QR_PNG} (encodes the WeChat login link)")
    print("QR code requested. Valid about 5 minutes. Scan with WeChat now.")
    return 0


def poll():
    try:
        with open(QR_JSON) as f:
            qr = json.load(f)
    except Exception:
        print("No qr.json found. Run: python3 bridge.py qr")
        return 1
    qrcode = qr["qrcode"]
    base = BASE
    verify_code = None
    refreshes = 0
    deadline = time.time() + 300
    while time.time() < deadline:
        path = f"/ilink/bot/get_qrcode_status?qrcode={urllib.request.quote(qrcode)}"
        if verify_code:
            path += f"&verify_code={urllib.request.quote(verify_code)}"
        try:
            # poll against current base (redirect host may change it)
            req = urllib.request.Request(base + path, headers=_common_headers(), method="GET")
            with urllib.request.urlopen(req, timeout=35) as r:
                resp = json.loads(r.read().decode())
        except Exception as e:
            resp = {"status": "wait"}
            print(f"poll error, retrying as wait: {e}")
        status = resp.get("status", "wait")
        _write_json(STATUS_JSON, {"status": status, "at": int(time.time())}, mode=0o644)
        print(f"status={status}", flush=True)
        if "need_verifycode" in status:
            print("NEED_VERIFYCODE: ask the user for the number shown on their phone, then rerun poll with that code.", flush=True)
            # wait for a verify code file the user flow can write
            code_file = os.path.join(DIR, "verify_code.txt")
            for _ in range(120):
                if os.path.exists(code_file):
                    with open(code_file) as f:
                        verify_code = f.read().strip()
                    os.remove(code_file)
                    break
                time.sleep(2)
            if not verify_code:
                print("No verify code supplied within 4 minutes. Stopping poll.")
                return 1
            continue
        if status == "scaned":
            verify_code = None
            continue
        if status == "scaned_but_redirect" and resp.get("redirect_host"):
            base = "https://" + resp["redirect_host"]
            continue
        if status == "confirmed":
            auth = {
                "bot_token": resp.get("bot_token"),
                "ilink_bot_id": resp.get("ilink_bot_id"),
                "baseurl": resp.get("baseurl") or base,
                "ilink_user_id": resp.get("ilink_user_id"),
            }
            if not auth["bot_token"]:
                print("confirmed but no bot_token in response")
                return 1
            _write_json(AUTH_JSON, auth)
            print("LOGIN CONFIRMED. Token saved to auth.json (0600).")
            return 0
        if status in ("expired", "verify_code_blocked"):
            refreshes += 1
            if refreshes > 3:
                print("Too many QR refreshes. Ask the user to start again later.")
                return 1
            print("QR expired/blocked, requesting a fresh QR code.")
            if get_qr() != 0:
                return 1
            with open(QR_JSON) as f:
                qr = json.load(f)
            qrcode = qr["qrcode"]
            verify_code = None
            deadline = time.time() + 300
            continue
        if status == "binded_redirect":
            print("This bot is already bound. No new token will be issued.")
            return 1
        # wait: keep polling
    print("QR polling timed out after 5 minutes. Request a fresh QR code.")
    return 1


def _load_auth():
    with open(AUTH_JSON) as f:
        return json.load(f)


def _base_info():
    return {"channel_version": CHANNEL_VERSION, "bot_agent": "Muse/1.0"}


def _notify(kind):
    auth = _load_auth()
    try:
        _post(f"/ilink/bot/msg/notify{kind}", {"base_info": _base_info()}, token=auth["bot_token"], timeout=10)
        print(f"notify{kind} ok", flush=True)
    except Exception as e:
        print(f"notify{kind} failed: {e}", flush=True)


def send_text(to_user_id, text, context_token=None):
    auth = _load_auth()
    import uuid
    body = {
        "msg": {
            "from_user_id": "",
            "to_user_id": to_user_id,
            "client_id": f"muse-{uuid.uuid4().hex[:16]}",
            "message_type": 2,
            "message_state": 2,
            "context_token": context_token,
            "item_list": [{"type": 1, "text_item": {"text": text}}],
        },
        "base_info": _base_info(),
    }
    resp = _post("/ilink/bot/sendmessage", body, token=auth["bot_token"], timeout=15)
    if resp.get("ret") not in (0, None):
        raise RuntimeError(f"sendMessage ret={resp.get('ret')} errmsg={resp.get('errmsg')}")
    print(f"sent to {to_user_id}: {text[:60]}", flush=True)
    return resp


def listen():
    auth = _load_auth()
    base = auth.get("baseurl") or BASE
    cursor_file = os.path.join(DIR, "cursor.txt")
    buf = ""
    if os.path.exists(cursor_file):
        with open(cursor_file) as f:
            buf = f.read().strip()
    _notify("start")
    print("listener started, long-polling getUpdates", flush=True)
    failures = 0
    while True:
        try:
            resp = _post(
                "/ilink/bot/getupdates",
                {"get_updates_buf": buf, "base_info": _base_info()},
                token=auth["bot_token"],
                timeout=40,
            )
        except Exception as e:
            failures += 1
            print(f"getUpdates error ({failures}): {e}", flush=True)
            time.sleep(5 if failures < 5 else 30)
            continue
        failures = 0
        if resp.get("ret") == -14 or resp.get("errcode") == -14:
            print("ret -14: pausing all requests for 1 hour", flush=True)
            time.sleep(3600)
            continue
        if resp.get("get_updates_buf"):
            buf = resp["get_updates_buf"]
            with open(cursor_file, "w") as f:
                f.write(buf)
        for msg in resp.get("msgs") or []:
            mid = msg.get("message_id") or msg.get("seq") or int(time.time() * 1000)
            path = os.path.join(DIR, "inbox", f"{mid}.json")
            if os.path.exists(path):
                continue
            with open(path, "w") as f:
                json.dump(msg, f, indent=2, ensure_ascii=False)
            text = ""
            for item in msg.get("item_list") or []:
                if item.get("type") == 1 and item.get("text_item"):
                    text += item["text_item"].get("text", "")
            print(f"inbox {mid} from {msg.get('from_user_id')} type={msg.get('message_type')}: {text[:80]}", flush=True)


def status():
    if os.path.exists(AUTH_JSON):
        with open(AUTH_JSON) as f:
            a = json.load(f)
        print(f"logged in: ilink_bot_id={a.get('ilink_bot_id')} ilink_user_id={a.get('ilink_user_id')}")
        return 0
    if os.path.exists(STATUS_JSON):
        with open(STATUS_JSON) as f:
            print(json.load(f))
    else:
        print("not logged in, no QR poll yet")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "qr"
    if cmd == "qr":
        sys.exit(get_qr())
    if cmd == "poll":
        sys.exit(poll())
    if cmd == "status":
        sys.exit(status())
    if cmd == "listen":
        listen()
        sys.exit(0)
    if cmd == "send":
        # python3 bridge.py send <to_user_id> <text> [context_token]
        if len(sys.argv) < 4:
            print("usage: bridge.py send <to_user_id> <text> [context_token]")
            sys.exit(2)
        send_text(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
        sys.exit(0)
    print("usage: bridge.py [qr|poll|status|listen|send]")
    sys.exit(2)
