const form = document.querySelector("#runForm");
const fileInput = document.querySelector("#documents");
const fileList = document.querySelector("#fileList");
const dropzone = document.querySelector("#dropzone");
const progress = document.querySelector("#progress");
const progressText = document.querySelector("#progressText");
const workspaceTitle = document.querySelector("#workspaceTitle");
const memoOutput = document.querySelector("#memoOutput");
const networkStatus = document.querySelector("#networkStatus");
const docCount = document.querySelector("#docCount");
const sourceCount = document.querySelector("#sourceCount");
const memoState = document.querySelector("#memoState");
const copyMemo = document.querySelector("#copyMemo");
const downloadMemo = document.querySelector("#downloadMemo");

let latestMemo = "";

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function renderSelectedFiles() {
  const files = Array.from(fileInput.files || []);
  fileList.innerHTML = "";
  for (const file of files) {
    const item = document.createElement("div");
    item.className = "file-pill";
    item.innerHTML = `<span>${file.name}</span><span>${formatBytes(file.size)}</span>`;
    fileList.appendChild(item);
  }
}

function setAgentWaiting() {
  document.querySelectorAll(".agent").forEach((node) => {
    node.classList.remove("complete");
    const id = node.dataset.agent;
    const titles = {
      1: "Company Extraction",
      2: "Industry Analysis",
      3: "Risk Identification",
      4: "Investment Thesis",
      5: "Challenge Review",
      6: "Final IC Memo",
    };
    node.innerHTML = `<div class="agent-head"><span>${id}</span><h3>${titles[id]}</h3></div><p>Queued.</p>`;
  });
}

function renderAgents(agents) {
  for (const agent of agents) {
    const node = document.querySelector(`.agent[data-agent="${agent.id}"]`);
    if (!node) continue;
    const items = agent.findings
      .slice(0, 4)
      .map((finding) => `<li>${escapeHtml(finding)}</li>`)
      .join("");
    node.classList.add("complete");
    node.innerHTML = `
      <div class="agent-head"><span>${agent.id}</span><h3>${escapeHtml(agent.name.replace(" Agent", ""))}</h3></div>
      <p>${escapeHtml(agent.objective)} Confidence: ${escapeHtml(agent.confidence)}.</p>
      <ul>${items}</ul>
    `;
  }
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function setBusy(isBusy) {
  form.querySelector("button[type='submit']").disabled = isBusy;
  progress.classList.toggle("hidden", !isBusy);
  memoState.textContent = isBusy ? "Running" : "Ready";
}

fileInput.addEventListener("change", renderSelectedFiles);

for (const eventName of ["dragenter", "dragover"]) {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragging");
  });
}

for (const eventName of ["dragleave", "drop"]) {
  dropzone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragging");
  });
}

dropzone.addEventListener("drop", (event) => {
  fileInput.files = event.dataTransfer.files;
  renderSelectedFiles();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData(form);
  data.set("onlineResearch", document.querySelector("#onlineResearch").checked ? "true" : "false");
  const company = data.get("company");
  workspaceTitle.textContent = `Running diligence on ${company}`;
  setAgentWaiting();
  setBusy(true);
  copyMemo.disabled = true;
  downloadMemo.disabled = true;
  latestMemo = "";
  memoOutput.textContent = "Workflow in progress...";
  networkStatus.textContent = "Collecting source material.";

  const messages = [
    "Agent 1 is extracting company information.",
    "Agent 2 is mapping market structure and competitors.",
    "Agent 3 is scanning for diligence risks.",
    "Agent 4 is drafting the investment thesis.",
    "Agent 5 is challenging the case.",
    "Agent 6 is assembling the IC package.",
  ];
  let messageIndex = 0;
  progressText.textContent = messages[0];
  const ticker = window.setInterval(() => {
    messageIndex = Math.min(messageIndex + 1, messages.length - 1);
    progressText.textContent = messages[messageIndex];
  }, 900);

  try {
    const response = await fetch("/api/run", { method: "POST", body: data });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Workflow failed.");
    renderAgents(result.agents);
    latestMemo = result.memo;
    memoOutput.textContent = result.memo;
    networkStatus.textContent = result.networkStatus;
    workspaceTitle.textContent = `${result.company} IC memo`;
    docCount.textContent = result.documents.length;
    sourceCount.textContent = result.research.length;
    memoState.textContent = "Complete";
    copyMemo.disabled = false;
    downloadMemo.disabled = false;
  } catch (error) {
    memoOutput.textContent = error.message;
    networkStatus.textContent = "The workflow did not complete.";
    memoState.textContent = "Error";
  } finally {
    window.clearInterval(ticker);
    setBusy(false);
  }
});

copyMemo.addEventListener("click", async () => {
  if (!latestMemo) return;
  await navigator.clipboard.writeText(latestMemo);
  copyMemo.textContent = "Copied";
  window.setTimeout(() => {
    copyMemo.textContent = "Copy";
  }, 1400);
});

downloadMemo.addEventListener("click", () => {
  if (!latestMemo) return;
  const company = document.querySelector("#company").value.trim().replace(/[^a-z0-9]+/gi, "-") || "company";
  const blob = new Blob([latestMemo], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${company}-ic-memo.md`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
});
