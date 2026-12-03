import os, urllib.request, requests, cv2, numpy as np
from flask import Flask, request

import re
FIX = "none"
_id = os.environ["BOT_TOKEN"].strip().split(":")[0]
_sec = re.sub(r"[^A-Za-z0-9_-]", "", os.environ.get("BOT_SECRET", "") if ":" not in os.environ["BOT_TOKEN"] else os.environ["BOT_TOKEN"].split(":", 1)[1])
TOKEN = _id + ":" + _sec
def _ok(t):
    try:
        return requests.get("https://api.telegram.org/bot%s/getMe" % t, timeout=10).json().get("ok")
    except Exception:
        return False
if not _ok(TOKEN):
    for name, cand in (("drop_first", _sec[1:]), ("drop_last", _sec[:-1])):
        if _ok(_id + ":" + cand):
            TOKEN = _id + ":" + cand
            FIX = name
            break
API = f"https://api.telegram.org/bot{TOKEN}"
MODEL = "/tmp/FSRCNN_x4.pb"
MODEL_URL = "https://raw.githubusercontent.com/Saafke/FSRCNN_Tensorflow/master/models/FSRCNN_x4.pb"
_sr = None

def get_sr():
    global _sr
    if _sr is None:
        if not os.path.exists(MODEL):
            urllib.request.urlretrieve(MODEL_URL, MODEL)
        s = cv2.dnn_superres.DnnSuperResImpl_create()
        s.readModel(MODEL)
        s.setModel("fsrcnn", 4)
        _sr = s
    return _sr

def enhance(data):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    h, w = img.shape[:2]
    if max(h, w) > 700:
        k = 700 / max(h, w)
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    out = get_sr().upsample(img)
    blur = cv2.GaussianBlur(out, (0, 0), 2)
    out = cv2.addWeighted(out, 1.5, blur, -0.5, 0)
    return cv2.imencode(".png", out)[1].tobytes()

app = Flask(__name__)

def send(chat, text):
    requests.post(API + "/sendMessage", data={"chat_id": chat, "text": text})

def webhook_url():
    base = os.environ.get("RENDER_EXTERNAL_URL", "https://wadehsora-bot.onrender.com")
    return base + "/hook/" + TOKEN.split(":")[1][:16]

@app.get("/")
def home():
    try:
        info = requests.get(API + "/getWebhookInfo", timeout=10).json()
        r = info.get("result", {})
        if not info.get("ok"):
            return "ok tg_error=%s %s len=%d fix=%s" % (info.get("error_code"), info.get("description"), len(TOKEN), FIX)
        if info.get("ok") and r.get("url") != webhook_url():
            sw = requests.post(API + "/setWebhook", data={"url": webhook_url()}, timeout=10).json()
            return "ok set=%s %s" % (sw.get("ok"), sw.get("description", ""))
        return "ok fix=" + FIX + " hook=%s pending=%s err=%s" % (bool(r.get("url")), r.get("pending_update_count"), r.get("last_error_message"))
    except Exception as e:
        return "ok error=%s" % type(e).__name__

@app.post("/hook/<secret>")
def hook(secret):
    if secret != TOKEN.split(":")[1][:16]:
        return "no", 403
    m = (request.get_json(silent=True) or {}).get("message") or {}
    chat = m.get("chat", {}).get("id")
    if not chat:
        return "ok"
    file_id = None
    if m.get("photo"):
        file_id = m["photo"][-1]["file_id"]
    elif m.get("document", {}).get("mime_type", "").startswith("image/"):
        file_id = m["document"]["file_id"]
    if m.get("text", "").startswith("/start"):
        send(chat, "ابعتلي أي صورة ملغوشة وهرجعهالك أوضح.")
    elif file_id:
        try:
            send(chat, "ثواني، بوضّح الصورة...")
            fp = requests.get(API + "/getFile", params={"file_id": file_id}).json()["result"]["file_path"]
            data = requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{fp}").content
            requests.post(API + "/sendDocument", data={"chat_id": chat}, files={"document": ("clear.png", enhance(data))})
        except Exception:
            send(chat, "حصلت مشكلة، جرب صورة تانية.")
    else:
        send(chat, "ابعتلي صورة.")
    return "ok"

try:
    _base = os.environ.get("RENDER_EXTERNAL_URL", "https://wadehsora-bot.onrender.com")
    requests.post(API + "/setWebhook", data={"url": _base + "/hook/" + TOKEN.split(":")[1][:16], "allowed_updates": '["message"]'}, timeout=15)
except Exception:
    pass
