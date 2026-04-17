const BASE_URL = "http://127.0.0.1:5001";

const carIdInput     = document.getElementById("car-id");
const outputFolder   = document.getElementById("output-folder");
const scrapeBtn      = document.getElementById("scrape-btn");
const postFolder     = document.getElementById("post-folder");
const priceInput     = document.getElementById("price");
const postBtn        = document.getElementById("post-btn");
const statusBadge    = document.getElementById("status-badge");
const continueBtn    = document.getElementById("continue-btn");
const logDiv         = document.getElementById("log");

let currentJobId = null;
let currentEs    = null;

// ── Auto-fill car ID from active tab ──────────────────────────────────────────
chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  const match = tabs[0]?.url?.match(/\/cars\/detail\/(\d+)/);
  if (match) carIdInput.value = match[1];
});

// ── Helpers ───────────────────────────────────────────────────────────────────
function setStatus(state) {
  statusBadge.textContent = state;
  statusBadge.className = `badge ${state}`;
}

function appendLog(text) {
  const line = document.createElement("div");
  const lower = text.toLowerCase();
  if (/\[error\]/.test(lower))        line.className = "log-error";
  else if (/\[warn\]/.test(lower))    line.className = "log-warn";
  else if (/press enter/.test(lower)) line.className = "log-pause";
  else if (/\[done\]/.test(lower))    line.className = "log-done";
  line.textContent = text;
  logDiv.appendChild(line);
  logDiv.scrollTop = logDiv.scrollHeight;
}

function closeSse() {
  if (currentEs) { currentEs.close(); currentEs = null; }
}

function openSse(jobId, onDone) {
  closeSse();
  const es = new EventSource(`${BASE_URL}/api/jobs/${jobId}/stream`);
  currentEs = es;

  es.onmessage = (e) => {
    const text = e.data;
    appendLog(text);
    if (/press enter/i.test(text)) {
      setStatus("paused");
      continueBtn.classList.remove("hidden");
    }
  };

  es.addEventListener("done", () => {
    es.close();
    currentEs = null;
    onDone();
  });

  es.onerror = () => {
    es.close();
    currentEs = null;
    setStatus("error");
  };
}

// ── Scrape ────────────────────────────────────────────────────────────────────
scrapeBtn.addEventListener("click", async () => {
  const carId = carIdInput.value.trim();
  const folder = outputFolder.value.trim() || "car_images";
  if (!carId) { appendLog("[ERROR] Car ID is required."); return; }

  scrapeBtn.disabled = true;
  postBtn.disabled   = true;
  logDiv.innerHTML   = "";
  setStatus("running");
  continueBtn.classList.add("hidden");

  try {
    const res = await fetch(`${BASE_URL}/api/scrape`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ car_id: carId, output_folder: folder }),
    });
    const { job_id } = await res.json();
    currentJobId = job_id;

    openSse(job_id, () => {
      setStatus("done");
      scrapeBtn.disabled = false;
      // Auto-fill post folder
      postFolder.value = `${folder}/${carId}`;
      postBtn.disabled = false;
    });
  } catch (err) {
    appendLog(`[ERROR] ${err.message}`);
    setStatus("error");
    scrapeBtn.disabled = false;
  }
});

// ── Post ──────────────────────────────────────────────────────────────────────
postBtn.addEventListener("click", async () => {
  const folder = postFolder.value.trim();
  if (!folder) { appendLog("[ERROR] Car folder is required."); return; }

  postBtn.disabled   = true;
  scrapeBtn.disabled = true;
  logDiv.innerHTML   = "";
  setStatus("running");
  continueBtn.classList.add("hidden");

  const body = { folder };
  const price = priceInput.value.trim();
  if (price) body.price = price;

  try {
    const res = await fetch(`${BASE_URL}/api/post`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const { job_id } = await res.json();
    currentJobId = job_id;

    openSse(job_id, () => {
      setStatus("done");
      postBtn.disabled   = false;
      scrapeBtn.disabled = false;
    });
  } catch (err) {
    appendLog(`[ERROR] ${err.message}`);
    setStatus("error");
    postBtn.disabled   = false;
    scrapeBtn.disabled = false;
  }
});

// ── Continue ──────────────────────────────────────────────────────────────────
continueBtn.addEventListener("click", async () => {
  if (!currentJobId) return;
  continueBtn.classList.add("hidden");
  setStatus("running");
  try {
    await fetch(`${BASE_URL}/api/jobs/${currentJobId}/continue`, { method: "POST" });
  } catch (err) {
    appendLog(`[ERROR] Continue failed: ${err.message}`);
  }
});
