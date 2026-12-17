import os
import re
import uuid
import yt_dlp
from flask import Flask, request, jsonify, send_file, after_this_request

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMP_DIR = os.path.join(BASE_DIR, "yt_downloads")
os.makedirs(TEMP_DIR, exist_ok=True)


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


def buscar_archivo_generado(prefijo):
    for nombre in os.listdir(TEMP_DIR):
        if nombre.startswith(prefijo):
            return os.path.join(TEMP_DIR, nombre)
    return None


@app.route("/api/descargar", methods=["POST", "OPTIONS"])
def api_descargar():
    if request.method == "OPTIONS":
        return "", 204

    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url or not url.startswith(("http://", "https://")) or not es_youtube(url):
        return jsonify({"ok": False, "error": "Pega un enlace válido de YouTube."}), 400

    job_id = uuid.uuid4().hex[:10]
    out_tpl = os.path.join(TEMP_DIR, f"{job_id}_%(title).80s.%(ext)s")

    ydl_opts = {
        "outtmpl": out_tpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "nocolor": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if "entries" in info and info["entries"]:
                info = info["entries"][0]
            titulo_limpio = limpiar_nombre(info.get("title") or info.get("id"))

        ruta_real = buscar_archivo_generado(job_id)
        if not ruta_real or not os.path.exists(ruta_real):
            return jsonify({"ok": False, "error": "No se encontró el archivo descargado."}), 500

        token_nombre = os.path.basename(ruta_real)
        return jsonify({
            "ok": True,
            "file": token_nombre,
            "titulo": titulo_limpio
        })
    except Exception as e:
        ruta_parcial = buscar_archivo_generado(job_id)
        if ruta_parcial and os.path.exists(ruta_parcial):
            os.remove(ruta_parcial)
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/archivo", methods=["GET"])
def api_archivo():
    archivo = os.path.basename(request.args.get("f", "").strip())
    nombre_descarga = limpiar_nombre(request.args.get("n", "video.mp4"))
    ruta = os.path.join(TEMP_DIR, archivo)

    if not archivo or not os.path.exists(ruta):
        return "Archivo no encontrado o expirado", 404

    @after_this_request
    def limpiar(response):
        try:
            if os.path.exists(ruta):
                os.remove(ruta)
        except Exception:
            pass
        return response

    return send_file(
        ruta,
        as_attachment=True,
        download_name=nombre_descarga,
        mimetype="application/octet-stream"
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=5000, threaded=True)
    