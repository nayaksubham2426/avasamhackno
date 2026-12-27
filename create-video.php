<?php
$pageTitle = 'Create New ISL Video';
$activePage = 'videos';
include __DIR__ . '/includes/header.php';
?>

<div class="container py-5" style="max-width: 780px;">
  <div class="text-center mb-4">
    <h1 class="section-heading">Create a New ISL Video</h1>
    <div class="divider mx-auto my-3"></div>
    <p class="text-muted">Provide your content by typing, speaking, or uploading a <code>.txt</code> file.</p>
  </div>

  <div class="panel-card p-4">
    <div id="alertBox" class="alert d-none"></div>

    <form id="videoForm">
      <div class="mb-3">
        <label class="form-label fw-bold">Video Title</label>
        <input id="title" type="text" class="form-control" required placeholder="e.g. Greeting Message">
      </div>
      <div class="mb-3">
        <label class="form-label fw-bold">Description</label>
        <textarea id="description" rows="3" class="form-control" required placeholder="What does this ISL video say?"></textarea>
      </div>
      <div class="row g-3 mb-3">
        <div class="col-md-6">
          <label class="form-label fw-bold">Creator Name</label>
          <input id="createdBy" type="text" class="form-control" required placeholder="Your name">
        </div>
        <div class="col-md-6">
          <label class="form-label fw-bold">Visibility</label>
          <select id="visibility" class="form-select">
            <option value="PUBLIC">Public (visible to everyone)</option>
            <option value="PRIVATE">Private (share via Video ID)</option>
          </select>
        </div>
      </div>

      <div class="mb-3">
        <label class="form-label fw-bold">Input Mode</label>
        <select id="modeSelect" class="form-select">
          <option value="text">Type text</option>
          <option value="speech">Speak through microphone</option>
          <option value="file">Upload .txt file</option>
        </select>
      </div>

      <div id="modeText" class="mb-3">
        <label class="form-label fw-bold">Content</label>
        <textarea id="textContent" rows="5" class="form-control" placeholder="Enter sentence or paragraph…"></textarea>
      </div>

      <div id="modeSpeech" class="mb-3 d-none">
        <div class="d-flex gap-2 mb-2">
          <button type="button" id="btnMicOn" class="btn btn-primary btn-sm">Mic On</button>
          <button type="button" id="btnMicOff" class="btn btn-outline-primary btn-sm">Mic Off</button>
          <button type="button" id="btnMicClear" class="btn btn-outline-secondary btn-sm">Clear</button>
        </div>
        <textarea id="speechContent" rows="4" class="form-control" placeholder="Spoken text appears here…"></textarea>
      </div>

      <div id="modeFile" class="mb-3 d-none">
        <label class="form-label fw-bold">Upload .txt file</label>
        <input id="fileContent" type="file" accept=".txt" class="form-control">
      </div>

      <button type="submit" class="btn btn-start btn-lg w-100">
        <i class="fa fa-check-circle me-1"></i> Create Video in MySQL
      </button>
    </form>
  </div>
</div>

<!-- Confirmation Modal -->
<div class="modal fade" id="createdModal" tabindex="-1">
  <div class="modal-dialog modal-dialog-centered">
    <div class="modal-content">
      <div class="modal-header bg-success text-white">
        <h5 class="modal-title">Video Created!</h5>
        <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
      </div>
      <div class="modal-body text-center">
        <p>Your shareable Video ID is:</p>
        <h3 id="modalVideoId" class="fw-bold text-primary"></h3>
      </div>
      <div class="modal-footer">
        <a id="modalWatchLink" href="videos.php" class="btn btn-start">Watch Video Now</a>
        <a href="videos.php" class="btn btn-outline-secondary">Back to Videos</a>
      </div>
    </div>
  </div>
</div>

<?php
$extraScripts = <<<'HTML'
<script>
document.addEventListener("DOMContentLoaded", () => {
  const modeSelect = document.getElementById("modeSelect");
  modeSelect.addEventListener("change", () => {
    document.getElementById("modeText").classList.toggle("d-none", modeSelect.value !== "text");
    document.getElementById("modeSpeech").classList.toggle("d-none", modeSelect.value !== "speech");
    document.getElementById("modeFile").classList.toggle("d-none", modeSelect.value !== "file");
  });

  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  let rec = null;
  if (SpeechRec) {
    rec = new SpeechRec();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = "en-IN";
    rec.onresult = (e) => {
      let t = "";
      for (let i = 0; i < e.results.length; i++) t += e.results[i][0].transcript;
      document.getElementById("speechContent").value = t.trim();
    };
  }
  document.getElementById("btnMicOn").addEventListener("click", () => rec && rec.start());
  document.getElementById("btnMicOff").addEventListener("click", () => rec && rec.stop());
  document.getElementById("btnMicClear").addEventListener("click", () => document.getElementById("speechContent").value = "");

  document.getElementById("videoForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const alertBox = document.getElementById("alertBox");
    alertBox.classList.add("d-none");

    let content = "";
    if (modeSelect.value === "text") content = document.getElementById("textContent").value.trim();
    else if (modeSelect.value === "speech") content = document.getElementById("speechContent").value.trim();
    else if (modeSelect.value === "file") {
      const f = document.getElementById("fileContent").files[0];
      if (f) content = await f.text();
    }

    const payload = {
      title: document.getElementById("title").value.trim(),
      description: document.getElementById("description").value.trim(),
      created_by: document.getElementById("createdBy").value.trim(),
      visibility: document.getElementById("visibility").value,
      content
    };

    try {
      const res = await fetch("api/videos.php", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.message || "Failed to save video.");
      document.getElementById("modalVideoId").textContent = data.videoId;
      document.getElementById("modalWatchLink").href = `video.php?id=${encodeURIComponent(data.videoId)}`;
      new bootstrap.Modal(document.getElementById("createdModal")).show();
    } catch (err) {
      alertBox.className = "alert alert-danger";
      alertBox.textContent = "Error: " + err.message;
      alertBox.classList.remove("d-none");
    }
  });
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
