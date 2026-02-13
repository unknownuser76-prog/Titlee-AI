# Titlee - Virtual Voice Conversational AI Assistant

Titlee is a futuristic voice-enabled assistant built with:
- Frontend: `HTML + CSS + JavaScript`
- Backend: `Python + FastAPI`

## Features Implemented

1. Open desktop apps (Windows command launch).
2. Open mobile Android apps (via `adb` package launch).
3. Camera analysis (capture frame from browser + AI vision analysis).
4. Emotional/personal conversational tone (`Titlee` persona prompt).
5. Write user text in Notepad.
6. Web search.
7. Weather + time info.
8. System information.
9. Network info/status.
10. Battery info.
11. AI image generation.
12. Female voice output in browser (best available female voice).

## Project Structure

```text
SnapVANI/
  backend/
    main.py
    requirements.txt
    .env.example
  frontend/
    index.html
    style.css
    app.js
  README.md
```

## Setup

1. Create virtual environment and install backend dependencies:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Configure environment variables:

```powershell
copy .env.example .env
```

3. Use OpenRouter in `backend/.env`:

```env
AI_PROVIDER=openrouter
OPENROUTER_API_KEY=your_real_key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_CHAT_MODEL=openai/gpt-4.1-mini
OPENROUTER_VISION_MODEL=openai/gpt-4.1-mini
OPENROUTER_IMAGE_MODEL=openai/gpt-5-image-mini
```

Optional direct OpenAI mode:

```env
AI_PROVIDER=openai
OPENAI_API_KEY=your_real_key
OPENAI_CHAT_MODEL=gpt-4.1-mini
OPENAI_VISION_MODEL=gpt-4.1-mini
OPENAI_IMAGE_MODEL=gpt-image-1.5
```

4. Start server:

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

5. Open app in browser:

```text
http://localhost:8000
```

## Notes

- Desktop app launching is OS-specific. This starter is tuned for Windows.
- Mobile app launch requires Android USB debugging and `adb` installed.
- Camera analysis, chat, and image generation require a valid model API key.
- If `AI_PROVIDER=openrouter`, the backend uses OpenRouter's OpenAI-compatible endpoint.
- Browser voice input uses SpeechRecognition and may work best in Chromium browsers.
