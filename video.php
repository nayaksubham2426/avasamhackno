<?php
$pageTitle = 'Watch ISL Video';
$activePage = 'videos';
$needsThree = true;
$videoId = trim((string)($_GET['id'] ?? 'DEMO-ISL-001'));
include __DIR__ . '/includes/header.php';
?>

<div class="container-fluid py-3 px-3">
  <div class="row g-3">
    <div class="col-lg-3">
      <div class="panel-card h-100">
        <label class="form-label fw-bold">Video ID</label>
        <input id="videoIdInput" type="text" class="form-control mb-2" value="<?= htmlspecialchars($videoId) ?>">
        <button id="btnLoadVideo" class="btn btn-start w-100 mb-3">
          <i class="fa fa-play me-1"></i> Start Video
        </button>
        <div id="videoAlert" class="alert alert-danger small d-none"></div>
        <hr>
        <h5 id="videoTitle" class="fw-bold mb-1"></h5>
        <p id="videoDesc" class="small text-muted mb-3"></p>
        <label class="form-label small fw-bold">Processed Text</label>
        <textarea id="processedText" rows="8" class="form-control" readonly></textarea>
      </div>
    </div>

    <div class="col-lg-7">
      <div id="avatarCanvas" class="avatar-stage"></div>
    </div>

    <div class="col-lg-2">
      <div class="panel-card h-100">
        <h6 class="fw-bold text-center mb-2">Select Avatar</h6>
        <div id="avatarList" class="row g-2 mb-3"></div>
        <label class="form-label small fw-bold mb-1">Speed: <span id="speedVal">0.10</span></label>
        <input id="speedSlider" type="range" class="form-range mb-3" min="0.03" max="0.40" step="0.01" value="0.10">
        <label class="form-label small fw-bold mb-1">Pause: <span id="pauseVal">650</span> ms</label>
        <input id="pauseSlider" type="range" class="form-range mb-3" min="0" max="2000" step="50" value="650">
        <button id="btnResetPose" class="btn btn-outline-secondary btn-sm w-100">Reset Pose</button>
      </div>
    </div>
  </div>
</div>

<?php
$extraScripts = <<<'HTML'
<script>
document.addEventListener("DOMContentLoaded", async () => {
  const dict = await SambhavAvatarEngine.fetchDictionary();
  const avatars = await SambhavAvatarEngine.fetchAvatars();
  const activeAvatar = avatars.find(a => Number(a.is_active) === 1) || avatars[0];

  const engine = new SambhavAvatarEngine.SambhavAvatar("#avatarCanvas", {
    speed: 0.10,
    pause: 650,
    dictionary: dict,
    onText: (t) => { document.getElementById("processedText").value = t; }
  });

  const listEl = document.getElementById("avatarList");
  function renderThumbs(selectedSlug) {
    listEl.innerHTML = "";
    avatars.forEach((av) => {
      const col = document.createElement("div");
      col.className = "col-6 col-lg-12";
      const thumb = document.createElement("div");
      thumb.className = "bot-thumb" + (av.slug === selectedSlug ? " selected" : "");
      thumb.innerHTML = `<img src="${av.preview_image}" alt="${av.display_name}"><div class="thumb-label">${av.display_name}</div>`;
      thumb.addEventListener("click", () => {
        renderThumbs(av.slug);
        engine.loadAvatar(av.model_path, av.display_name);
      });
      col.appendChild(thumb);
      listEl.appendChild(col);
    });
  }
  renderThumbs(activeAvatar.slug);
  await engine.loadAvatar(activeAvatar.model_path, activeAvatar.display_name);

  document.getElementById("btnLoadVideo").addEventListener("click", async () => {
    const id = document.getElementById("videoIdInput").value.trim();
    const alertEl = document.getElementById("videoAlert");
    alertEl.classList.add("d-none");
    try {
      const res = await fetch(`api/videos.php?id=${encodeURIComponent(id)}`, { cache: "no-store" });
      const data = await res.json();
      if (!data.success || !data.video) throw new Error(data.message || "Video ID not found.");
      document.getElementById("videoTitle").textContent = data.video.title;
      document.getElementById("videoDesc").textContent = data.video.description;
      engine.signText(data.video.content);
    } catch (e) {
      alertEl.textContent = e.message;
      alertEl.classList.remove("d-none");
    }
  });

  document.getElementById("speedSlider").addEventListener("input", (e) => {
    engine.speed = parseFloat(e.target.value);
    document.getElementById("speedVal").textContent = engine.speed.toFixed(2);
  });
  document.getElementById("pauseSlider").addEventListener("input", (e) => {
    engine.pause = parseInt(e.target.value, 10);
    document.getElementById("pauseVal").textContent = engine.pause;
  });
  document.getElementById("btnResetPose").addEventListener("click", () => engine.resetPose());
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
