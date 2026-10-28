(() => {
  "use strict";

  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("fileInput");
  const browseBtn = document.getElementById("browseBtn");
  const bgOptions = document.getElementById("bgOptions");
  const colorPicker = document.getElementById("colorPicker");
  const fileListSection = document.getElementById("fileListSection");
  const fileGrid = document.getElementById("fileGrid");
  const fileCountEl = document.getElementById("fileCount");
  const clearAllBtn = document.getElementById("clearAllBtn");
  const removeBgBtn = document.getElementById("removeBgBtn");
  const resetBtn = document.getElementById("resetBtn");
  const downloadZipBtn = document.getElementById("downloadZipBtn");
  const globalProgress = document.getElementById("globalProgress");
  const progressBar = document.getElementById("progressBar");
  const progressCount = document.getElementById("progressCount");
  const progressLabel = document.getElementById("progressLabel");
  const alertArea = document.getElementById("alertArea");
  const cardTemplate = document.getElementById("fileCardTemplate");

  const ACCEPTED_EXT = ["png", "jpg", "jpeg", "webp", "bmp", "tiff", "tif", "gif"];
  const MAX_FILES = 15;

  /** @type {Map<string, {jobId:string|null, file:File, status:string, cardEl:HTMLElement}>} */
  const items = new Map();
  let bgMode = "transparent";
  let localIdCounter = 0;

  function showAlert(message, type = "danger") {
    const id = `alert-${Date.now()}`;
    alertArea.insertAdjacentHTML(
      "beforeend",
      `<div id="${id}" class="alert alert-${type} alert-floating alert-dismissible fade show" role="alert">
         ${escapeHtml(message)}
         <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
       </div>`
    );
    setTimeout(() => document.getElementById(id)?.remove(), 8000);
  }

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function extOf(filename) {
    return (filename.split(".").pop() || "").toLowerCase();
  }

  function bytesToSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  // ---------- Drag & Drop / Browse ----------
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  browseBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    fileInput.click();
  });

  ["dragenter", "dragover"].forEach((evt) =>
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((evt) =>
    dropzone.addEventListener(evt, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.remove("dragover");
    })
  );
  dropzone.addEventListener("drop", (e) => {
    handleFiles(e.dataTransfer.files);
  });
  fileInput.addEventListener("change", (e) => {
    handleFiles(e.target.files);
    fileInput.value = "";
  });

  function handleFiles(fileList) {
    const incoming = Array.from(fileList);
    if (incoming.length === 0) return;

    if (items.size + incoming.length > MAX_FILES) {
      showAlert(`You can process up to ${MAX_FILES} images per batch.`);
      return;
    }

    const valid = [];
    for (const file of incoming) {
      const ext = extOf(file.name);
      if (!ACCEPTED_EXT.includes(ext)) {
        showAlert(`"${file.name}" is not a supported format.`);
        continue;
      }
      if (file.size === 0) {
        showAlert(`"${file.name}" is empty.`);
        continue;
      }
      if (file.size > 15 * 1024 * 1024) {
        showAlert(`"${file.name}" exceeds the 15MB limit.`);
        continue;
      }
      valid.push(file);
    }
    if (valid.length === 0) return;

    valid.forEach(addFileCard);
    fileListSection.hidden = false;
    bgOptions.hidden = false;
    updateFileCount();
  }

  function addFileCard(file) {
    const localId = `local-${++localIdCounter}`;
    const node = cardTemplate.content.firstElementChild.cloneNode(true);
    node.dataset.localId = localId;

    const beforeImg = node.querySelector(".before-img");
    const objectUrl = URL.createObjectURL(file);
    beforeImg.src = objectUrl;

    node.querySelector(".file-name").textContent = file.name;
    node.querySelector(".file-name").title = file.name;
    node.querySelector(".file-status").textContent = bytesToSize(file.size);

    node.querySelector(".remove-file-btn").addEventListener("click", () => removeItem(localId));

    fileGrid.appendChild(node);

    items.set(localId, {
      jobId: null,
      file,
      status: "ready",
      cardEl: node,
      objectUrl,
    });
  }

  function removeItem(localId) {
    const item = items.get(localId);
    if (!item) return;
    URL.revokeObjectURL(item.objectUrl);
    item.cardEl.remove();
    items.delete(localId);
    updateFileCount();
    if (items.size === 0) resetUI();
  }

  function updateFileCount() {
    fileCountEl.textContent = String(items.size);
    fileListSection.hidden = items.size === 0;
  }

  clearAllBtn.addEventListener("click", resetUI);
  resetBtn.addEventListener("click", resetUI);

  function resetUI() {
    for (const item of items.values()) {
      URL.revokeObjectURL(item.objectUrl);
    }
    items.clear();
    fileGrid.innerHTML = "";
    fileListSection.hidden = true;
    bgOptions.hidden = true;
    globalProgress.hidden = true;
    downloadZipBtn.hidden = true;
    alertArea.innerHTML = "";
    progressBar.style.width = "0%";
  }

  // ---------- Background mode selection ----------
  document.querySelectorAll(".option-chip").forEach((chip) => {
    chip.addEventListener("click", (e) => {
      if (e.target === colorPicker) return;
      document.querySelectorAll(".option-chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      bgMode = chip.dataset.mode;
    });
  });
  colorPicker.addEventListener("input", () => {
    document.querySelectorAll(".option-chip").forEach((c) => c.classList.remove("active"));
    colorPicker.closest(".option-chip").classList.add("active");
    bgMode = "color";
  });

  // ---------- Processing ----------
  removeBgBtn.addEventListener("click", processAll);

  async function processAll() {
    if (items.size === 0) return;
    removeBgBtn.disabled = true;
    globalProgress.hidden = false;
    progressLabel.textContent = "Uploading images…";
    downloadZipBtn.hidden = true;
    alertArea.innerHTML = "";

    const localIds = Array.from(items.keys());
    let done = 0;
    const total = localIds.length;
    progressCount.textContent = `0 / ${total}`;

    try {
      // Step 1: upload all files together
      const formData = new FormData();
      localIds.forEach((id) => formData.append("files", items.get(id).file));

      const uploadRes = await fetch("/api/upload", { method: "POST", body: formData });
      const uploadData = await uploadRes.json();
      if (!uploadRes.ok) throw new Error(uploadData.error || "Upload failed.");

      uploadData.files.forEach((entry, idx) => {
        const item = items.get(localIds[idx]);
        item.jobId = entry.job_id;
        item.cardEl.dataset.jobId = entry.job_id;
        setCardStatus(item, "Uploaded — processing…");
        toggleSpinner(item, true);
      });

      progressLabel.textContent = "Removing backgrounds…";

      // Step 2: process each sequentially to keep server load predictable
      for (const localId of localIds) {
        const item = items.get(localId);
        if (!item || !item.jobId) continue;
        try {
          const body = new FormData();
          body.append("bg_mode", bgMode);
          if (bgMode === "color") body.append("bg_color", colorPicker.value);

          const res = await fetch(`/api/remove-bg/${item.jobId}`, { method: "POST", body });
          const data = await res.json();
          if (!res.ok) throw new Error(data.error || "Processing failed.");

          applyResult(item, data);
        } catch (err) {
          setCardStatus(item, `Failed: ${err.message}`, true);
          toggleSpinner(item, false);
        } finally {
          done += 1;
          progressCount.textContent = `${done} / ${total}`;
          progressBar.style.width = `${Math.round((done / total) * 100)}%`;
        }
      }

      const anyProcessed = Array.from(items.values()).some((i) => i.status === "processed");
      if (anyProcessed) {
        downloadZipBtn.hidden = items.size < 2;
        showAlert("Background removal complete!", "success");
      }
    } catch (err) {
      showAlert(err.message || "Something went wrong.");
    } finally {
      removeBgBtn.disabled = false;
      progressLabel.textContent = "Done";
    }
  }

  function toggleSpinner(item, show) {
    item.cardEl.querySelector(".img-spinner").classList.toggle("d-none", !show);
  }

  function setCardStatus(item, text, isError = false) {
    const el = item.cardEl.querySelector(".file-status");
    el.textContent = text;
    el.classList.toggle("text-danger", isError);
  }

  function applyResult(item, data) {
    item.status = "processed";
    toggleSpinner(item, false);
    setCardStatus(item, "Background removed ✓");

    const afterPane = item.cardEl.querySelector(".after-pane");
    const beforePane = item.cardEl.querySelector(".before-pane");
    const afterImg = item.cardEl.querySelector(".after-img");

    afterImg.src = `${data.processed_url}?t=${Date.now()}`;
    afterPane.classList.remove("d-none");
    beforePane.classList.add("d-none");

    const downloadBtn = item.cardEl.querySelector(".download-single-btn");
    downloadBtn.href = data.download_url;
    downloadBtn.classList.remove("d-none");
  }

  // ---------- Downloads ----------
  downloadZipBtn.addEventListener("click", async () => {
    const jobIds = Array.from(items.values())
      .filter((i) => i.status === "processed")
      .map((i) => i.jobId);
    if (jobIds.length === 0) return;

    try {
      const res = await fetch("/api/download-zip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_ids: jobIds }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || "ZIP download failed.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "background-removed-images.zip";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showAlert(err.message);
    }
  });
})();
