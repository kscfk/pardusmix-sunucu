#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PardusMix - Alpemix Benzeri Uzaktan Erişim Merkez Sunucusu (MEB Fatih Uyumlu)
- Birden fazla akıllı tahtayı aynı anda ID + Parola ile yönetir.
- Hem Pardus tahtalar hem Windows/Android istemciler sadece dışa doğru HTTPS (443) kullanır.
- Android ve tarayıcılar için gömülü ID + Parola girişli tam ekran arayüz sunar.
"""

import os
import queue
import threading
import time
from flask import Flask, Response, jsonify, render_template_string, request

app = Flask(__name__)
PORT = int(os.environ.get("PORT", "8080"))

# Tahta oturumları: { "123456789": {"password": "...", "name": "...", "frame": b"", "last_seen": float, "queue": Queue()} }
TAHTALAR = {}
KILIT = threading.Lock()

ANDROID_HTML = r"""
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<meta name="mobile-web-app-capable" content="yes">
<title>PardusMix - Uzaktan Erişim</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }
  body { background: #0b1120; color: #f8fafc; font-family: system-ui, -apple-system, sans-serif; height: 100dvh; display: flex; flex-direction: column; overflow: hidden; }
  #login-screen { position: fixed; inset: 0; background: #0b1120; display: flex; align-items: center; justify-content: center; padding: 20px; z-index: 99; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 24px; width: 100%; max-width: 350px; display: flex; flex-direction: column; gap: 12px; box-shadow: 0 10px 30px rgba(0,0,0,0.4); }
  .card h1 { font-size: 20px; text-align: center; color: #38bdf8; }
  .card p { font-size: 13px; color: #94a3b8; text-align: center; margin-bottom: 4px; }
  label { font-size: 12px; color: #cbd5e1; font-weight: 600; }
  input { background: #0f172a; color: #fff; border: 1px solid #475569; border-radius: 8px; padding: 10px 12px; font-size: 15px; width: 100%; }
  button { background: #2563eb; color: #fff; border: none; border-radius: 8px; padding: 10px 14px; font-size: 14px; font-weight: 600; cursor: pointer; white-space: nowrap; }
  button:active { background: #1d4ed8; }
  .btn-dark { background: #334155; }
  .btn-warn { background: #d97706; }
  .btn-red { background: #dc2626; }
  #toolbar { background: #1e293b; padding: 6px; display: flex; gap: 6px; overflow-x: auto; align-items: center; border-bottom: 1px solid #334155; }
  #toolbar button, #toolbar input { padding: 7px 10px; font-size: 13px; }
  #metin-in { min-width: 120px; flex: 1; }
  #screen-wrap { flex: 1; background: #000; display: flex; align-items: center; justify-content: center; overflow: hidden; }
  #screen { max-width: 100%; max-height: 100%; object-fit: contain; touch-action: none; user-select: none; }
  #float-btn { position: fixed; bottom: 12px; right: 12px; width: 44px; height: 44px; border-radius: 50%; display: none; align-items: center; justify-content: center; z-index: 50; background: rgba(37,99,235,0.85); }
</style>
</head>
<body>

<div id="login-screen">
  <div class="card">
    <h1>PardusMix</h1>
    <p>Akıllı Tahta Uzaktan Erişim (Android / Web)</p>
    <div>
      <label>Tahta ID (9 Haneli)</label>
      <input type="text" id="id-in" inputmode="numeric" placeholder="Örn: 482 910 354">
    </div>
    <div>
      <label>Parola</label>
      <input type="password" id="pw-in" placeholder="Parola">
    </div>
    <button onclick="baglan()">Tahtaya Bağlan</button>
    <p id="err" style="color:#f87171; display:none;"></p>
  </div>
</div>

<div id="toolbar">
  <button onclick="tamEkran()">Tam Ekran</button>
  <button class="btn-dark" id="mod-btn" onclick="modDegistir()">Sol Tık</button>
  <button class="btn-dark" onclick="komut('scroll',{amount:4})">▲</button>
  <button class="btn-dark" onclick="komut('scroll',{amount:-4})">▼</button>
  <button class="btn-dark" onclick="komut('key',{key:'enter'})">Enter</button>
  <button class="btn-dark" onclick="komut('key',{key:'backspace'})">Sil</button>
  <button class="btn-dark" onclick="komut('key',{key:'esc'})">ESC</button>
  <input id="metin-in" placeholder="Metin yaz...">
  <button onclick="metinGonder()">Yaz</button>
  <button class="btn-warn" onclick="gizle()">Gizle</button>
  <button class="btn-red" onclick="cikis()">Çık</button>
</div>
<button id="float-btn" onclick="goster()">☰</button>

<div id="screen-wrap"><img id="screen" draggable="false" /></div>

<script>
  let TID = "", TPW = "", MOD = "left";

  function baglan() {
    TID = document.getElementById("id-in").value.replace(/\s+/g, "");
    TPW = document.getElementById("pw-in").value.trim();
    const err = document.getElementById("err");
    err.style.display = "none";
    fetch(`/api/check?id=${encodeURIComponent(TID)}&password=${encodeURIComponent(TPW)}`)
      .then(r => {
        if (r.ok) {
          document.getElementById("login-screen").style.display = "none";
          document.getElementById("screen").src = `/api/video_feed?id=${encodeURIComponent(TID)}&password=${encodeURIComponent(TPW)}&t=${Date.now()}`;
        } else {
          err.innerText = "Tahta çevrimdışı veya ID / Parola hatalı!";
          err.style.display = "block";
        }
      })
      .catch(() => {
        err.innerText = "Merkez sunucuya ulaşılamadı!";
        err.style.display = "block";
      });
  }

  function komut(action, data) {
    fetch("/api/command", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ id: TID, password: TPW, action: action, data: data })
    }).catch(() => {});
  }

  function modDegistir() {
    const b = document.getElementById("mod-btn");
    if (MOD === "left") { MOD = "double"; b.innerText = "Çift Tık"; }
    else if (MOD === "double") { MOD = "right"; b.innerText = "Sağ Tık"; }
    else { MOD = "left"; b.innerText = "Sol Tık"; }
  }

  function tamEkran() {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
    else document.exitFullscreen().catch(() => {});
  }

  function gizle() { document.getElementById("toolbar").style.display = "none"; document.getElementById("float-btn").style.display = "flex"; }
  function goster() { document.getElementById("toolbar").style.display = "flex"; document.getElementById("float-btn").style.display = "none"; }
  function cikis() { location.reload(); }

  function metinGonder() {
    const i = document.getElementById("metin-in");
    if (i.value) { komut("type", { text: i.value }); i.value = ""; }
  }

  const img = document.getElementById("screen");
  img.addEventListener("click", (e) => {
    const r = img.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    if (x >= 0 && x <= 1 && y >= 0 && y <= 1) komut("click", { x: x, y: y, button: MOD });
  });
</script>
</body>
</html>
"""


def temiz_id(raw):
    return str(raw or "").replace(" ", "").strip()


def dogrula(tid, pw):
    with KILIT:
        t = TAHTALAR.get(tid)
        if not t:
            return None
        if t["password"] != pw:
            return None
        if time.time() - t["last_seen"] > 30:
            return None
        return t


@app.route("/")
def index():
    return render_template_string(ANDROID_HTML)


@app.route("/api/register", methods=["POST"])
def register():
    d = request.get_json(silent=True) or {}
    tid = temiz_id(d.get("id"))
    pw = str(d.get("password", "")).strip()
    name = str(d.get("name", "Pardus Tahta"))
    if not tid or not pw:
        return jsonify(error="Eksik bilgi"), 400
    with KILIT:
        if tid not in TAHTALAR:
            TAHTALAR[tid] = {"password": pw, "name": name, "frame": b"", "last_seen": time.time(), "queue": queue.Queue()}
        else:
            TAHTALAR[tid]["password"] = pw
            TAHTALAR[tid]["name"] = name
            TAHTALAR[tid]["last_seen"] = time.time()
    return jsonify(status="ok")


@app.route("/api/push_frame", methods=["POST"])
def push_frame():
    tid = temiz_id(request.args.get("id"))
    pw = str(request.args.get("password", "")).strip()
    with KILIT:
        t = TAHTALAR.get(tid)
        if not t or t["password"] != pw:
            return ("Yetkisiz", 403)
        t["frame"] = request.get_data()
        t["last_seen"] = time.time()
    return ("OK", 200)


@app.route("/api/poll_commands")
def poll_commands():
    tid = temiz_id(request.args.get("id"))
    pw = str(request.args.get("password", "")).strip()
    with KILIT:
        t = TAHTALAR.get(tid)
        if not t or t["password"] != pw:
            return ("Yetkisiz", 403)
        t["last_seen"] = time.time()
        q = t["queue"]

    komutlar = []
    try:
        komutlar.append(q.get(timeout=5))
        while not q.empty():
            komutlar.append(q.get_nowait())
    except queue.Empty:
        pass
    return jsonify(commands=komutlar)


@app.route("/api/check")
def check():
    tid = temiz_id(request.args.get("id"))
    pw = str(request.args.get("password", "")).strip()
    t = dogrula(tid, pw)
    if not t:
        return ("Yetkisiz veya Çevrimdışı", 403)
    return jsonify(status="ok", name=t["name"])


@app.route("/api/video_feed")
def video_feed():
    tid = temiz_id(request.args.get("id"))
    pw = str(request.args.get("password", "")).strip()
    if not dogrula(tid, pw):
        return ("Yetkisiz", 403)

    def akis():
        while True:
            t = dogrula(tid, pw)
            if not t:
                break
            kare = t["frame"]
            if kare:
                yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + kare + b"\r\n")
            time.sleep(0.08)

    return Response(akis(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/command", methods=["POST"])
def command():
    d = request.get_json(silent=True) or {}
    tid = temiz_id(d.get("id"))
    pw = str(d.get("password", "")).strip()
    t = dogrula(tid, pw)
    if not t:
        return ("Yetkisiz", 403)
    t["queue"].put({"action": d.get("action"), "data": d.get("data", {})})
    return jsonify(status="ok")


if __name__ == "__main__":
    print(f"PardusMix Merkez Sunucusu {PORT} portunda çalışıyor...")
    app.run(host="0.0.0.0", port=PORT, threaded=True)
