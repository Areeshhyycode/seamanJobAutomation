const API = "http://127.0.0.1:8000";
const $ = (id) => document.getElementById(id);
const setStatus = (t) => ($("status").textContent = t);

async function api(path, opts) {
  const r = await fetch(API + path, opts);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r;
}

async function loadJobs() {
  setStatus("Loading jobs...");
  try {
    const [jobs, apps] = await Promise.all([
      api("/jobs?min_score=60").then((r) => r.json()),
      api("/applications").then((r) => r.json()),
    ]);
    const applied = new Set(apps.filter((a) => a.status === "sent").map((a) => a.job_id));
    const list = $("jobs");
    list.innerHTML = "";
    for (const j of jobs.filter((j) => j.source_url)) {
      const li = document.createElement("li");
      if (applied.has(j.id)) li.className = "done";
      li.innerHTML = `
        <div class="row"><b></b><span class="score"></span></div>
        <div class="meta"></div>
        <div class="actions">
          <button class="secondary open">Open</button>
          <button class="secondary mark">${applied.has(j.id) ? "Applied ✓" : "Mark applied"}</button>
        </div>`;
      li.querySelector("b").textContent = j.title || j.rank || "Job";
      li.querySelector(".score").textContent = j.score;
      li.querySelector(".meta").textContent =
        [j.vessel_type, j.salary, j.company].filter(Boolean).join(" · ") || "details on the website";
      li.querySelector(".open").onclick = () => chrome.tabs.create({ url: j.source_url });
      li.querySelector(".mark").onclick = async () => {
        await api(`/jobs/${j.id}/applied-on-site`, { method: "POST" });
        loadJobs();
      };
      list.appendChild(li);
    }
    setStatus(`${jobs.length} matched jobs (score 60+)`);
  } catch (e) {
    setStatus("Backend not running. Start it first (see README). " + e.message);
  }
}

async function fillPage() {
  setStatus("Getting profile and CV...");
  try {
    const profile = await api("/profile").then((r) => r.json());
    const cvBlob = await api("/cv").then((r) => r.blob());
    const cvB64 = await new Promise((res) => {
      const fr = new FileReader();
      fr.onload = () => res(fr.result.split(",")[1]);
      fr.readAsDataURL(cvBlob);
    });
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["fill.js"],
    }).then(() => chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: (p, cv) => window.__seamanFill(p, cv),
      args: [profile, cvB64],
    }));
    setStatus(`Filled ${result.filled} field(s)${result.cv ? " + CV attached" : ""}. Check everything, then press Submit yourself.`);
  } catch (e) {
    setStatus("Could not fill: " + e.message);
  }
}

$("fill").onclick = fillPage;
$("refresh").onclick = loadJobs;
loadJobs();
