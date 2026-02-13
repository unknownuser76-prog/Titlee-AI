const apiBase = "";
const chatLog = document.getElementById("chatLog");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const resultPanel = document.getElementById("resultPanel");
const voiceBtn = document.getElementById("voiceBtn");
const speakToggleBtn = document.getElementById("speakToggle");
const cameraFeed = document.getElementById("cameraFeed");
const captureCanvas = document.getElementById("captureCanvas");
const startCameraBtn = document.getElementById("startCamera");
const analyzeCameraBtn = document.getElementById("analyzeCamera");

let stream = null;
let ttsEnabled = true;
let selectedVoice = null;

function setResult(data) {
  resultPanel.textContent = typeof data === "string" ? data : JSON.stringify(data, null, 2);
}

function addMessage(text, role) {
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = text;
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
}

function pickFemaleVoice() {
  const voices = window.speechSynthesis.getVoices();
  const femaleHint = /female|zira|samantha|aria|jenny|google us english/i;
  selectedVoice = voices.find((v) => femaleHint.test(v.name.toLowerCase())) || voices[0] || null;
}

function speak(text) {
  if (!ttsEnabled || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  if (!selectedVoice) pickFemaleVoice();
  if (selectedVoice) utterance.voice = selectedVoice;
  utterance.rate = 1;
  utterance.pitch = 1.15;
  window.speechSynthesis.speak(utterance);
}

async function callApi(path, method = "GET", body) {
  const res = await fetch(`${apiBase}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

async function sendChat(message) {
  addMessage(message, "user");
  try {
    const data = await callApi("/api/chat", "POST", { message });
    addMessage(data.reply, "ai");
    speak(data.reply);
  } catch (err) {
    addMessage(`Error: ${err.message}`, "ai");
  }
}

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const message = chatInput.value.trim();
  if (!message) return;
  chatInput.value = "";
  await sendChat(message);
});

voiceBtn.addEventListener("click", () => {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    setResult("Speech recognition is not supported in this browser.");
    return;
  }
  const recognition = new SpeechRecognition();
  recognition.lang = "en-US";
  recognition.onresult = async (event) => {
    const transcript = event.results[0][0].transcript;
    chatInput.value = transcript;
    await sendChat(transcript);
  };
  recognition.onerror = () => setResult("Voice recognition failed.");
  recognition.start();
});

speakToggleBtn.addEventListener("click", () => {
  ttsEnabled = !ttsEnabled;
  speakToggleBtn.textContent = ttsEnabled ? "Voice On" : "Voice Off";
});

window.speechSynthesis.onvoiceschanged = pickFemaleVoice;
pickFemaleVoice();

async function handleAction(action) {
  try {
    if (action === "openDesktop") {
      const target = prompt("Desktop app name (e.g. notepad, chrome, calc):", "notepad");
      if (!target) return;
      setResult(await callApi("/api/open-app/desktop", "POST", { target, platform_type: "desktop" }));
      return;
    }

    if (action === "openMobile") {
      const packageName = prompt("Android package name (ADB required):", "com.whatsapp");
      if (!packageName) return;
      setResult(await callApi("/api/open-app/mobile", "POST", { package_name: packageName }));
      return;
    }

    if (action === "writeNotepad") {
      const text = prompt("What should Titlee write in Notepad?");
      if (!text) return;
      setResult(await callApi("/api/notepad/write", "POST", { text, file_name: "titlee_note.txt" }));
      return;
    }

    if (action === "searchWeb") {
      const query = prompt("Web search query:");
      if (!query) return;
      setResult(await callApi("/api/web-search", "POST", { query }));
      return;
    }

    if (action === "weather") {
      const city = prompt("City name for weather:", "New York");
      if (!city) return;
      setResult(await callApi("/api/weather", "POST", { city }));
      return;
    }

    if (action === "time") {
      const timezone = prompt("Timezone (optional), e.g. Asia/Kolkata or America/New_York:", "");
      setResult(await callApi("/api/time", "POST", { timezone: timezone || null }));
      return;
    }

    if (action === "system") {
      setResult(await callApi("/api/system-info"));
      return;
    }

    if (action === "network") {
      setResult(await callApi("/api/network-info"));
      return;
    }

    if (action === "battery") {
      setResult(await callApi("/api/battery-info"));
      return;
    }

    if (action === "generateImage") {
      const promptText = prompt("Image prompt:");
      if (!promptText) return;
      const data = await callApi("/api/generate-image", "POST", { prompt: promptText, size: "1024x1024" });
      setResult({ prompt: data.prompt, hint: "Image generated. Opening in new tab..." });
      const win = window.open();
      win.document.write(`<img src="data:image/png;base64,${data.image_b64}" style="max-width:100%"/>`);
      return;
    }
  } catch (err) {
    setResult(`Error: ${err.message}`);
  }
}

document.querySelectorAll("button[data-action]").forEach((btn) => {
  btn.addEventListener("click", () => handleAction(btn.dataset.action));
});

startCameraBtn.addEventListener("click", async () => {
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    cameraFeed.srcObject = stream;
    setResult("Camera stream started.");
  } catch (err) {
    setResult(`Camera error: ${err.message}`);
  }
});

analyzeCameraBtn.addEventListener("click", async () => {
  if (!stream) {
    setResult("Start camera first.");
    return;
  }
  const width = cameraFeed.videoWidth || 640;
  const height = cameraFeed.videoHeight || 480;
  captureCanvas.width = width;
  captureCanvas.height = height;
  const ctx = captureCanvas.getContext("2d");
  ctx.drawImage(cameraFeed, 0, 0, width, height);
  const imageDataUrl = captureCanvas.toDataURL("image/jpeg", 0.9);

  try {
    const prompt = prompt("What should Titlee analyze?", "Describe people, objects, and mood in this scene.");
    const data = await callApi("/api/camera/analyze", "POST", {
      image_data_url: imageDataUrl,
      prompt: prompt || "Describe this scene in detail.",
    });
    setResult(data.analysis);
    addMessage(`Camera Analysis: ${data.analysis}`, "ai");
    speak(data.analysis);
  } catch (err) {
    setResult(`Error: ${err.message}`);
  }
});

addMessage("Hi, I am Titlee🦋. I can help with voice chat, apps, camera, search, and system tools.", "ai");
