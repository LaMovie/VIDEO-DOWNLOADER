import os
import re
import urllib.request
import yt_dlp
from flask import Flask, request, jsonify, Response, stream_with_context

app = Flask(__name__)


@app.route("/")
def home():
    return "OK", 200


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
    return resp


def limpiar_nombre(texto):
    texto = re.sub(r'[\\/*?:"<>|\r\n]+', "", texto or "video").strip()
    return (texto[:80] or "video") + ".mp4"


def es_youtube(url):
    return bool(re.search(r"(youtube\.com|youtu\.be)", url, re.I))


@app.route("/api/resolver", methods=["POST", "OPTIONS"])
def api_resolver():
    if request.method == "OPTIONS":
        return "", 204

    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url or not url.startswith(("http://", "https://")):
        return jsonify({"ok": False, "error": "Enlace no válido."}), 400

    ydl_opts = {
        # Prioriza archivo único con audio + video (ideal para streaming/proxy directo)
        "format": "best[ext=mp4][acodec!=none][vcodec!=none]/best[acodec!=none][vcodec!=none]/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
        },
    }

    if os.path.exists("cookies.txt"):
        ydl_opts["cookiefile"] = "cookies.txt"

    if es_youtube(url):
        ydl_opts["extractor_args"] = {
            "youtube": {
                "player_client": ["android", "web"]
            }
        }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if "entries" in info and info["entries"]:
                info = info["entries"][0]

            direct_url = info.get("url")
            if not direct_url and info.get("requested_formats"):
                for fmt in info["requested_formats"]:
                    if fmt.get("url") and fmt.get("acodec") != "none" and fmt.get("vcodec") != "none":
                        direct_url = fmt.get("url")
                        break
                if not direct_url:
                    direct_url = info["requested_formats"][0].get("url")

            if not direct_url:
                return jsonify({"ok": False, "error": "No se obtuvo enlace directo del video."}), 422

            titulo = limpiar_nombre(info.get("title") or info.get("id"))
            return jsonify({
                "ok": True,
                "titulo": titulo,
                "direct_url": direct_url,
                "thumb": info.get("thumbnail") or ""
            })
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/bajar", methods=["GET"])
def api_bajar():
    src = request.args.get("u", "").strip()
    nombre = limpiar_nombre(request.args.get("n", "video.mp4"))
    if not src.startswith(("http://", "https://")):
        return "URL inválida", 400

    req = urllib.request.Request(
        src,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": "https://www.youtube.com/" if es_youtube(src) else src,
        },
    )

    try:
        upstream = urllib.request.urlopen(req, timeout=30)
    except Exception as e:
        return f"Error al obtener el stream: {e}", 502

    def generar():
        try:
            while True:
                chunk = upstream.read(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    headers = {
        "Content-Disposition": f'attachment; filename="{nombre}"',
        "Content-Type": upstream.headers.get("Content-Type", "video/mp4"),
    }
    cl = upstream.headers.get("Content-Length")
    if cl:
        headers["Content-Length"] = cl

    return Response(stream_with_context(generar()), headers=headers)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, threaded=True)
    
    
    
    
    
    
    
    
    