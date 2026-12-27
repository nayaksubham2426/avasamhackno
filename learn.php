<?php
$pageTitle = 'Learn ISL Signs';
$activePage = 'learn';
$needsThree = true;
include __DIR__ . '/includes/header.php';
?>

<div class="container-fluid py-3 px-3">
  <div class="row g-3">
    <div class="col-lg-3">
      <div class="panel-card h-100" style="max-height: calc(100vh - 110px); overflow-y: auto;">
        <div class="d-flex justify-content-between align-items-center mb-2">
          <h5 class="fw-bold mb-0">Alphabets (A–Z)</h5>
          <span id="dictBadge" class="badge bg-secondary">Loading…</span>
        </div>
        <div id="alphaButtons" class="row g-2 mb-4"></div>

        <h5 class="fw-bold mb-2">Words</h5>
        <div id="wordButtons" class="row g-2 mb-4"></div>

        <div id="phraseSection" style="display:none;">
          <h5 class="fw-bold mb-2">Phrases</h5>
          <div id="phraseButtons" class="row g-2 mb-3"></div>
        </div>

        <a href="dictionary.php" class="btn btn-outline-primary btn-sm w-100 mt-2">
          <i class="fa fa-plus me-1"></i> Add More Signs
        </a>
      </div>
    </div>

    <div class="col-lg-7">
      <div id="avatarCanvas" class="avatar-stage"></div>
    </div>

    <div class="col-lg-2">
      <div class="panel-card h-100">
        <h6 class="fw-bold text-center mb-2">Select Avatar</h6>
        <div id="avatarList" class="row g-2 mb-3"></div>

        <label class="form-label small fw-bold mb-1">
          Speed: <span id="speedVal">0.10</span>
        </label>
        <input id="speedSlider" type="range" class="form-range mb-3" min="0.03" max="0.40" step="0.01" value="0.10">

        <label class="form-label small fw-bold mb-1">
          Pause: <span id="pauseVal">650</span> ms
        </label>
        <input id="pauseSlider" type="range" class="form-range mb-3" min="0" max="2000" step="50" value="650">

        <button id="btnResetPose" class="btn btn-outline-secondary btn-sm w-100">
          <i class="fa fa-refresh me-1"></i> Reset Pose
        </button>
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

  const badge = document.getElementById("dictBadge");
  badge.textContent = dict.source === "mysql" ? "MySQL" : "Local Seed";
  badge.className = dict.source === "mysql" ? "badge bg-success" : "badge bg-warning text-dark";

  const engine = new SambhavAvatarEngine.SambhavAvatar("#avatarCanvas", {
    speed: 0.10,
    pause: 650,
    dictionary: dict
  });

  // Render A-Z
  const alphaEl = document.getElementById("alphaButtons");
  Object.keys(dict.alphabets || {}).sort().forEach((letter) => {
    const col = document.createElement("div");
    col.className = "col-3";
    const btn = document.createElement("button");
    btn.className = "sign-btn w-100";
    btn.textContent = letter;
    btn.addEventListener("click", () => engine.playSingle(letter, "ALPHABET"));
    col.appendChild(btn);
    alphaEl.appendChild(col);
  });

  // Render words
  const wordEl = document.getElementById("wordButtons");
  Object.keys(dict.words || {}).sort().forEach((word) => {
    const col = document.createElement("div");
    col.className = "col-6";
    const btn = document.createElement("button");
    btn.className = "sign-btn word-btn w-100";
    btn.textContent = word;
    btn.addEventListener("click", () => engine.playSingle(word, "WORD"));
    col.appendChild(btn);
    wordEl.appendChild(col);
  });

  // Render phrases
  const phraseKeys = Object.keys(dict.phrases || {}).sort();
  if (phraseKeys.length) {
    document.getElementById("phraseSection").style.display = "block";
    const phraseEl = document.getElementById("phraseButtons");
    phraseKeys.forEach((phrase) => {
      const col = document.createElement("div");
      col.className = "col-12";
      const btn = document.createElement("button");
      btn.className = "sign-btn phrase-btn w-100";
      btn.textContent = phrase;
      btn.addEventListener("click", () => engine.playSingle(phrase, "PHRASE"));
      col.appendChild(btn);
      phraseEl.appendChild(col);
    });
  }

  // Avatars
  const listEl = document.getElementById("avatarList");
  const activeAvatar = avatars.find(a => Number(a.is_active) === 1) || avatars[0];
  function renderThumbs(selectedSlug) {
    listEl.innerHTML = "";
    avatars.forEach((av) => {
      const col = document.createElement("div");
      col.className = "col-6 col-lg-12";
      const thumb = document.createElement("div");
      thumb.className = "bot-thumb" + (av.slug === selectedSlug ? " selected" : "");
      thumb.innerHTML = `
        <img src="${av.preview_image}" alt="${av.display_name}" onerror="this.src='assets/img/avatar_megan.png'">
        <div class="thumb-label">${av.display_name}</div>
      `;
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
