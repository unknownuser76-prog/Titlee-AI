import base64
import os
import platform
import re
import socket
import subprocess
import tempfile
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil
import requests
from dotenv import load_dotenv
from duckduckgo_search import DDGS
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENROUTER_HTTP_REFERER = os.getenv("OPENROUTER_HTTP_REFERER")
OPENROUTER_X_TITLE = os.getenv("OPENROUTER_X_TITLE", "Titlee")
AI_PROVIDER = os.getenv("AI_PROVIDER", "").strip().lower()
if not AI_PROVIDER:
    AI_PROVIDER = "openrouter" if OPENROUTER_API_KEY else "openai"

if AI_PROVIDER == "openrouter":
    CHAT_MODEL = os.getenv("OPENROUTER_CHAT_MODEL", "openai/gpt-4.1-mini")
    VISION_MODEL = os.getenv("OPENROUTER_VISION_MODEL", "openai/gpt-4.1-mini")
    IMAGE_MODEL = os.getenv("OPENROUTER_IMAGE_MODEL", "openai/gpt-5-image-mini")
else:
    CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4.1-mini")
    VISION_MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4.1-mini")
    IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1.5")

CHAT_MAX_TOKENS = int(os.getenv("CHAT_MAX_TOKENS", "800"))
VISION_MAX_TOKENS = int(os.getenv("VISION_MAX_TOKENS", "700"))


def build_client() -> OpenAI | None:
    if AI_PROVIDER == "openrouter":
        if not OPENROUTER_API_KEY:
            return None
        default_headers = {}
        if OPENROUTER_HTTP_REFERER:
            default_headers["HTTP-Referer"] = OPENROUTER_HTTP_REFERER
        if OPENROUTER_X_TITLE:
            default_headers["X-Title"] = OPENROUTER_X_TITLE
        return OpenAI(
            base_url=OPENROUTER_BASE_URL,
            api_key=OPENROUTER_API_KEY,
            default_headers=default_headers or None,
        )

    if not OPENAI_API_KEY:
        return None
    return OpenAI(api_key=OPENAI_API_KEY)


client = build_client()

SYSTEM_PROMPT = (
    "You are Titlee, a warm and emotionally intelligent female AI assistant. "
    "Keep responses clear, kind, and practical."
)
CREATOR_REPLY = os.getenv("CREATOR_REPLY", "My creator is DHURV SAGAR.")

DESKTOP_APP_ALIASES = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "chrome": "chrome",
    "edge": "msedge",
    "vscode": "code",
    "whatsapp": "whatsapp",
    "telegram": "telegram",
    "spotify": "spotify",
}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)


class OpenAppRequest(BaseModel):
    target: str = Field(min_length=1)
    platform_type: str = Field(default="desktop")


class MobileAppRequest(BaseModel):
    package_name: str = Field(min_length=1)


class NotepadRequest(BaseModel):
    text: str = Field(min_length=1)
    file_name: str = Field(default="titlee_note.txt")


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)


class WeatherRequest(BaseModel):
    city: str = Field(min_length=1)


class TimeRequest(BaseModel):
    timezone: str | None = None


class ImageRequest(BaseModel):
    prompt: str = Field(min_length=1)
    size: str = "1024x1024"


class CameraAnalysisRequest(BaseModel):
    image_data_url: str = Field(min_length=20)
    prompt: str = "Analyze this camera frame and describe what you see."


app = FastAPI(title="Titlee Assistant API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def require_ai() -> OpenAI:
    if client is None:
        if AI_PROVIDER == "openrouter":
            msg = "OPENROUTER_API_KEY is missing. Add it to backend/.env and restart the server."
        else:
            msg = "OPENAI_API_KEY is missing. Add it to backend/.env and restart the server."
        raise HTTPException(
            status_code=400,
            detail=msg,
        )
    return client


def extract_text_from_completion(completion: Any) -> str:
    try:
        content = completion.choices[0].message.content
    except Exception:
        return ""

    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text") or item.get("output_text")
            else:
                text = getattr(item, "text", None) or getattr(item, "output_text", None)
            if text:
                parts.append(str(text))
        return "\n".join(parts).strip()

    return str(content).strip()


def extract_image_b64_from_openrouter_completion(completion: Any) -> str | None:
    try:
        message = completion.choices[0].message
    except Exception:
        return None

    images = getattr(message, "images", None)
    if images is None and isinstance(message, dict):
        images = message.get("images")
    if images is None:
        extra = getattr(message, "model_extra", None)
        if isinstance(extra, dict):
            images = extra.get("images")
    if not images:
        return None

    first = images[0]
    image_url = first.get("image_url") if isinstance(first, dict) else getattr(first, "image_url", None)
    if not image_url:
        extra = getattr(first, "model_extra", None)
        if isinstance(extra, dict):
            image_url = extra.get("image_url")
    if not image_url:
        return None

    if image_url.startswith("data:image"):
        _, b64 = image_url.split(",", 1)
        return b64

    response = requests.get(image_url, timeout=20)
    response.raise_for_status()
    return base64.b64encode(response.content).decode("ascii")


def normalize_text(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", value.lower())
    return " ".join(cleaned.split())


def is_creator_question(message: str) -> bool:
    text = normalize_text(message)
    if not text:
        return False

    direct_phrases = (
        "who created you",
        "who made you",
        "who built you",
        "who developed you",
        "who designed you",
        "who programmed you",
        "who is behind you",
        "who made titlee",
        "who created titlee",
    )
    if any(phrase in text for phrase in direct_phrases):
        return True

    if "creator" in text and ("who" in text or "name" in text):
        return True

    return False


def open_desktop_target(raw_target: str) -> dict[str, Any]:
    target = DESKTOP_APP_ALIASES.get(raw_target.lower(), raw_target)
    try:
        if target.startswith(("http://", "https://")):
            webbrowser.open(target)
        elif platform.system() == "Windows":
            subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
        else:
            subprocess.Popen([target], shell=False)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to open target '{raw_target}': {exc}") from exc
    return {"status": "launched", "target": raw_target, "resolved_target": target}


def internet_connected(timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection(("8.8.8.8", 53), timeout=timeout):
            return True
    except OSError:
        return False


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict[str, str]:
    if is_creator_question(req.message):
        return {"reply": CREATOR_REPLY}

    ai = require_ai()
    try:
        completion = ai.chat.completions.create(
            model=CHAT_MODEL,
            max_tokens=CHAT_MAX_TOKENS,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": req.message},
            ],
        )
        reply = extract_text_from_completion(completion)
        if not reply:
            raise RuntimeError("No reply text returned by model.")
        return {"reply": reply}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Chat request failed: {exc}") from exc


@app.post("/api/open-app/desktop")
def open_desktop_app(req: OpenAppRequest) -> dict[str, Any]:
    if req.platform_type.lower() != "desktop":
        raise HTTPException(status_code=400, detail="Use /api/open-app/mobile for mobile launch.")
    return open_desktop_target(req.target)


@app.post("/api/open-app/mobile")
def open_mobile_app(req: MobileAppRequest) -> dict[str, Any]:
    try:
        subprocess.run(
            [
                "adb",
                "shell",
                "monkey",
                "-p",
                req.package_name,
                "-c",
                "android.intent.category.LAUNCHER",
                "1",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail="ADB not found. Install Android platform tools.") from exc
    except subprocess.CalledProcessError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to launch mobile app: {exc.stderr}") from exc
    return {"status": "launched", "package_name": req.package_name}


@app.post("/api/notepad/write")
def write_in_notepad(req: NotepadRequest) -> dict[str, Any]:
    safe_name = "".join(ch for ch in req.file_name if ch.isalnum() or ch in ("_", "-", ".")) or "titlee_note.txt"
    if not safe_name.lower().endswith(".txt"):
        safe_name += ".txt"

    desktop_path = Path.home() / "Desktop"
    output_dir = desktop_path if desktop_path.exists() else Path(tempfile.gettempdir())
    output_file = output_dir / safe_name

    try:
        output_file.write_text(req.text, encoding="utf-8")
        if platform.system() == "Windows":
            subprocess.Popen(["notepad.exe", str(output_file)], shell=False)
        else:
            webbrowser.open(output_file.as_uri())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to write/open note: {exc}") from exc

    return {"status": "written", "path": str(output_file)}


@app.post("/api/web-search")
def web_search(req: SearchRequest) -> dict[str, Any]:
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(req.query, max_results=5))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Search failed: {exc}") from exc
    return {"query": req.query, "results": results}


@app.post("/api/weather")
def weather(req: WeatherRequest) -> dict[str, Any]:
    geocode = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": req.city, "count": 1},
        timeout=8,
    )
    geocode.raise_for_status()
    geocode_data = geocode.json()
    results = geocode_data.get("results") or []
    if not results:
        raise HTTPException(status_code=404, detail=f"City '{req.city}' not found.")

    loc = results[0]
    forecast = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": loc["latitude"],
            "longitude": loc["longitude"],
            "current": "temperature_2m,apparent_temperature,wind_speed_10m,relative_humidity_2m",
            "timezone": "auto",
        },
        timeout=8,
    )
    forecast.raise_for_status()
    current = forecast.json().get("current", {})

    return {
        "city": loc.get("name"),
        "country": loc.get("country"),
        "timezone": forecast.json().get("timezone"),
        "current": current,
    }


@app.post("/api/time")
def time_info(req: TimeRequest) -> dict[str, Any]:
    if req.timezone:
        try:
            data = requests.get(
                f"https://worldtimeapi.org/api/timezone/{req.timezone}",
                timeout=8,
            )
            data.raise_for_status()
            payload = data.json()
            return {
                "timezone": payload.get("timezone"),
                "datetime": payload.get("datetime"),
                "utc_offset": payload.get("utc_offset"),
            }
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to fetch timezone data: {exc}") from exc

    return {
        "timezone": "local",
        "datetime": datetime.now().astimezone().isoformat(),
    }


@app.get("/api/system-info")
def system_info() -> dict[str, Any]:
    uname = platform.uname()
    boot_time = datetime.fromtimestamp(psutil.boot_time()).isoformat()
    disk_root = Path(os.getenv("SystemDrive", "C:") + "\\") if platform.system() == "Windows" else Path("/")
    disk = psutil.disk_usage(str(disk_root))
    memory = psutil.virtual_memory()

    return {
        "os": f"{uname.system} {uname.release}",
        "version": uname.version,
        "machine": uname.machine,
        "processor": uname.processor,
        "cpu_percent": psutil.cpu_percent(interval=0.4),
        "memory": {
            "total_gb": round(memory.total / (1024**3), 2),
            "used_gb": round(memory.used / (1024**3), 2),
            "percent": memory.percent,
        },
        "disk": {
            "total_gb": round(disk.total / (1024**3), 2),
            "used_gb": round(disk.used / (1024**3), 2),
            "percent": disk.percent,
        },
        "boot_time": boot_time,
    }


@app.get("/api/network-info")
def network_info() -> dict[str, Any]:
    interfaces = []
    addrs = psutil.net_if_addrs()
    stats = psutil.net_if_stats()
    for name, values in addrs.items():
        ipv4 = [v.address for v in values if v.family == socket.AF_INET]
        entry = {
            "name": name,
            "ipv4": ipv4,
            "is_up": stats.get(name).isup if name in stats else False,
            "speed_mbps": stats.get(name).speed if name in stats else 0,
        }
        interfaces.append(entry)

    public_ip = None
    try:
        public_ip = requests.get("https://api.ipify.org", params={"format": "json"}, timeout=6).json().get("ip")
    except Exception:
        public_ip = None

    counters = psutil.net_io_counters()
    return {
        "internet_connected": internet_connected(),
        "public_ip": public_ip,
        "interfaces": interfaces,
        "traffic": {
            "bytes_sent_mb": round(counters.bytes_sent / (1024 * 1024), 2),
            "bytes_recv_mb": round(counters.bytes_recv / (1024 * 1024), 2),
        },
    }


@app.get("/api/battery-info")
def battery_info() -> dict[str, Any]:
    battery = psutil.sensors_battery()
    if battery is None:
        return {
            "available": False,
            "message": "Battery information is not available on this device.",
        }

    return {
        "available": True,
        "percent": battery.percent,
        "plugged": battery.power_plugged,
        "seconds_left": battery.secsleft,
    }


@app.post("/api/generate-image")
def generate_image(req: ImageRequest) -> dict[str, Any]:
    ai = require_ai()
    if AI_PROVIDER == "openrouter":
        try:
            completion = ai.chat.completions.create(
                model=IMAGE_MODEL,
                messages=[{"role": "user", "content": req.prompt}],
                extra_body={
                    "modalities": ["image", "text"],
                    "image": {"size": req.size},
                },
            )
            image_b64 = extract_image_b64_from_openrouter_completion(completion)
            if not image_b64:
                raise RuntimeError("No image payload returned by OpenRouter model.")
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Image generation failed: {exc}") from exc
    else:
        try:
            result = ai.images.generate(model=IMAGE_MODEL, prompt=req.prompt, size=req.size)
            image_b64 = result.data[0].b64_json
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Image generation failed: {exc}") from exc

    return {"prompt": req.prompt, "image_b64": image_b64}


@app.post("/api/camera/analyze")
def analyze_camera(req: CameraAnalysisRequest) -> dict[str, Any]:
    ai = require_ai()
    try:
        completion = ai.chat.completions.create(
            model=VISION_MODEL,
            max_tokens=VISION_MAX_TOKENS,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": req.prompt},
                        {"type": "image_url", "image_url": {"url": req.image_data_url}},
                    ],
                },
            ],
        )
        analysis = extract_text_from_completion(completion)
        if not analysis:
            raise RuntimeError("No analysis text returned by model.")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Camera analysis failed: {exc}") from exc

    return {"analysis": analysis}


@app.get("/")
def frontend_root() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found. Create frontend/index.html")
    return FileResponse(index_path)
