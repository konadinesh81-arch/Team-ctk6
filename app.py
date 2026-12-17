import hashlib
import os
import secrets
import time
from functools import wraps
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()

def clamp_bots(val) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return 1
    return max(1, min(100, n))

ADMIN_USER = os.environ.get("ADMIN_USER", "HUKUM")
ADMIN_PASS = os.environ.get("ADMIN_PASS", "HUKUM1")

users = {
    ADMIN_USER: {
        "username": ADMIN_USER,
        "password_hash": hash_pw(ADMIN_PASS),
        "role": "admin",
        "limit": 100,
        "created_by": "system",
    }
}
sessions = {}

SERVERS = [
    {
        "id": "111000111000111",
        "name": "Team CTK HQ",
        "voice_channels": [
            {"id": "111001", "name": "General VC"},
            {"id": "111002", "name": "BGMI Squad 1"},
            {"id": "111003", "name": "BGMI Squad 2"},
            {"id": "111004", "name": "Free Fire Lobby"},
            {"id": "111005", "name": "Music Lounge"},
            {"id": "111006", "name": "Chill & Talk"},
            {"id": "111007", "name": "AFK Zone"},
        ],
    },
    {
        "id": "222000222000222",
        "name": "Madhu Playz Community",
        "voice_channels": [
            {"id": "222001", "name": "Live Stream VC"},
            {"id": "222002", "name": "Waiting Room"},
            {"id": "222003", "name": "Team Voice 1"},
            {"id": "222004", "name": "Team Voice 2"},
            {"id": "222005", "name": "24/7 Music"},
        ],
    },
]

accounts = {}
audio_state = {
    "volume": 100,
    "filters": {
        "bass_boost": False,
        "nightcore": False,
        "distortion": False,
        "mono": False,
    },
    "playing": False,
}
activity_logs = []

def log_event(level, message):
    activity_logs.insert(0, {
        "timestamp": time.strftime("%H:%M:%S"),
        "level": level,
        "message": message,
    })
    if len(activity_logs) > 200:
        activity_logs.pop()

def get_current_user():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth.split(" ", 1)[1].strip()
    username = sessions.get(token)
    return users.get(username) if username else None

def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Unauthorized"}), 401
        return fn(user, *args, **kwargs)
    return wrapper

def build_ffmpeg_options():
    af = [f"volume={audio_state['volume'] / 100.0:.2f}"]
    f = audio_state["filters"]
    if f["bass_boost"]:
        af.append("bass=g=12:f=110:w=0.6")
    if f["nightcore"]:
        af.append("asetrate=48000*1.25,aresample=48000")
    if f["distortion"]:
        af.append("acrusher=level_in=1:level_out=1:bits=4:mode=log:aa=1")
    if f["mono"]:
        af.append("pan=mono|c0=0.5*c0+0.5*c1")
    return {
        "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
        "options": f'-vn -af "{",".join(af)}"'
    }

@app.route("/")
def serve_dashboard():
    if os.path.exists("index.html"):
        return send_from_directory(".", "index.html")
    return send_from_directory(".", "discord-control-dashboard.html")

@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    username = data.get("username", "").strip()
    password = data.get("password", "")
    user = users.get(username)
    if not user or user["password_hash"] != hash_pw(password):
        return jsonify({"error": "Invalid username or password"}), 401
    token = secrets.token_hex(24)
    sessions[token] = username
    log_event("INFO", f"{username} ({user['role']}) logged in.")
    return jsonify({"token": token, "username": username, "role": user["role"]})

@app.route("/api/users/create", methods=["POST"])
@require_auth
def create_user(user):
    if user["role"] not in ("admin", "reseller"):
        return jsonify({"error": "Permission denied"}), 403
    data = request.get_json(force=True)
    new_u = data.get("username", "").strip()
    new_p = data.get("password", "")
    role = data.get("role", "user")
    limit = clamp_bots(data.get("limit", 10))

    if not new_u or not new_p:
        return jsonify({"error": "Username and password required"}), 400
    if new_u in users:
        return jsonify({"error": "Username already exists"}), 409
    if user["role"] == "reseller":
        role = "user"
        allocated = sum(u["limit"] for u in users.values() if u["created_by"] == user["username"])
        available = max(0, user["limit"] - allocated)
        if available <= 0:
            return jsonify({"error": "Reseller bot allocation full"}), 400
        limit = min(limit, available)

    users[new_u] = {
        "username": new_u,
        "password_hash": hash_pw(new_p),
        "role": role,
        "limit": limit,
        "created_by": user["username"],
    }
    log_event("ACTION", f"{user['username']} created {role} account '{new_u}' (limit {limit}).")
    return jsonify({"ok": True, "username": new_u, "role": role, "limit": limit})

@app.route("/api/servers", methods=["GET"])
@require_auth
def list_servers(user):
    return jsonify({"servers": SERVERS})

@app.route("/api/status", methods=["GET"])
@require_auth
def get_status(user):
    user_accounts = [a for a in accounts.values() if user["role"] == "admin" or a["owner"] == user["username"]]
    managed_users = []
    if user["role"] == "admin":
        managed_users = [
            {k: v for k, v in u.items() if k != "password_hash"} for u in users.values()
        ]
    elif user["role"] == "reseller":
        managed_users = [
            {k: v for k, v in u.items() if k != "password_hash"}
            for u in users.values() if u["created_by"] == user["username"]
        ]

    return jsonify({
        "user": {"username": user["username"], "role": user["role"], "limit": user["limit"]},
        "managed_users": managed_users,
        "total_accounts": len(user_accounts),
        "active_vc": sum(1 for a in user_accounts if a["vc_id"]),
        "audio": audio_state,
        "ffmpeg": build_ffmpeg_options(),
        "accounts": user_accounts,
        "logs": activity_logs[:60],
    })

@app.route("/api/accounts/import", methods=["POST"])
@require_auth
def import_tokens(user):
    data = request.get_json(force=True)
    tokens = data.get("tokens", [])
    owned_count = sum(1 for a in accounts.values() if a["owner"] == user["username"])
    added = 0
    for token in tokens:
        token = token.strip()
        if not token or token in accounts:
            continue
        if owned_count >= user["limit"]:
            log_event("WARN", f"{user['username']} hit token limit ({user['limit']}).")
            break
        acc_id = f"acc_{len(accounts) + 1}"
        masked = f"{token[:6]}...{token[-4:]}" if len(token) > 10 else "***"
        accounts[token] = {
            "id": acc_id,
            "owner": user["username"],
            "token_masked": masked,
            "status": "online",
            "vc_id": None,
            "vc_name": None,
            "muted": False,
            "deafened": False,
        }
        added += 1
        owned_count += 1
    log_event("INFO", f"{user['username']} imported {added} self-bot account(s).")
    return jsonify({"added": added})

@app.route("/api/vc/bulk", methods=["POST"])
@require_auth
def bulk_vc_action(user):
    data = request.get_json(force=True)
    action = data.get("action")
    vc_id = data.get("vc_id")
    vc_name = data.get("vc_name") or vc_id

    for acc in accounts.values():
        if user["role"] != "admin" and acc["owner"] != user["username"]:
            continue
        if action == "join" and vc_id:
            acc["vc_id"] = str(vc_id)
            acc["vc_name"] = vc_name
        elif action == "leave":
            acc["vc_id"] = None
            acc["vc_name"] = None
        elif action == "mute":
            acc["muted"] = True
        elif action == "unmute":
            acc["muted"] = False
        elif action == "deafen":
            acc["deafened"] = True
        elif action == "undeafen":
            acc["deafened"] = False

    log_event("ACTION", f"{user['username']} ran bulk '{action}'" + (f" -> {vc_name}" if action == "join" else ""))
    return jsonify({"ok": True})

@app.route("/api/vc/account", methods=["POST"])
@require_auth
def single_vc_action(user):
    data = request.get_json(force=True)
    acc_id = data.get("id")
    action = data.get("action")
    vc_id = data.get("vc_id")
    vc_name = data.get("vc_name") or vc_id

    target = next((a for a in accounts.values() if a["id"] == acc_id), None)
    if not target or (user["role"] != "admin" and target["owner"] != user["username"]):
        return jsonify({"error": "Account not found"}), 404

    if action == "join" and vc_id:
        target["vc_id"] = str(vc_id)
        target["vc_name"] = vc_name
    elif action == "leave":
        target["vc_id"] = None
        target["vc_name"] = None
    elif action == "mute":
        target["muted"] = not target["muted"]
    elif action == "deafen":
        target["deafened"] = not target["deafened"]

    log_event("INFO", f"{acc_id}: {action}" + (f" -> {vc_name}" if action == "join" else ""))
    return jsonify({"ok": True, "account": target})

@app.route("/api/audio", methods=["POST"])
@require_auth
def update_audio(user):
    data = request.get_json(force=True)
    if "volume" in data:
        vol = max(0, min(2000, int(data["volume"])))
        audio_state["volume"] = vol
        log_event("WARN" if vol > 500 else "INFO", f"Master volume set to {vol}%")
    if "filters" in data and isinstance(data["filters"], dict):
        for k, v in data["filters"].items():
            if k in audio_state["filters"]:
                audio_state["filters"][k] = bool(v)
        log_event("INFO", f"FFmpeg filters updated: {build_ffmpeg_options()['options']}")
    if "playing" in data:
        audio_state["playing"] = bool(data["playing"])
        log_event("INFO", f"Playback {'STARTED' if audio_state['playing'] else 'STOPPED'}")

    return jsonify({"ok": True, "audio": audio_state})

@app.route("/api/logs/clear", methods=["POST"])
@require_auth
def clear_logs(user):
    activity_logs.clear()
    return jsonify({"ok": True})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
