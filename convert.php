<?php
$pageTitle = 'Convert Text & Speech to ISL';
$activePage = 'convert';
$needsThree = true;
include __DIR__ . '/includes/header.php';
?>

<div class="container-fluid py-3 px-3">
  <div class="row g-3">
    <!-- Left Control Column -->
    <div class="col-lg-3">
      <div class="panel-card h-100">
        <div class="d-flex justify-content-between align-items-center mb-2">
          <h6 class="fw-bold mb-0"><i class="fa fa-sign-language me-1 text-primary"></i> Processed Text</h6>
          <span id="dictSourceBadge" class="badge bg-secondary">Loading…</span>
        </div>
        <textarea id="processedText" rows="3" class="form-control mb-3" readonly placeholder="Signed words/letters will appear here…"></textarea>

        <h6 class="fw-bold mb-1">
          Speech Recognition: <span id="micState" class="badge bg-secondary">Off</span>
        </h6>
        <div class="d-flex gap-2 mb-2">
          <button id="btnMicOn" class="btn btn-primary btn-sm flex-fill">
            <i class="fa fa-microphone me-1"></i> Mic On
          </button>
          <button id="btnMicOff" class="btn btn-outline-primary btn-sm flex-fill">
            <i class="fa fa-microphone-slash me-1"></i> Off
          </button>
          <button id="btnMicClear" class="btn btn-outline-secondary btn-sm">Clear</button>
        </div>
        <textarea id="speechInput" rows="2" class="form-control mb-2" placeholder="Speech transcript appears here…"></textarea>
        <button id="btnSignSpeech" class="btn btn-start w-100 mb-3">
          <i class="fa fa-play me-1"></i> Sign Speech Input
        </button>

        <h6 class="fw-bold mb-1">Text / Sentence Input</h6>
        <textarea id="textInput" rows="3" class="form-control mb-2" placeholder="Try: YOU TIME HOME PERSON HELLO"></textarea>
        <div class="d-flex gap-2 mb-2">
          <button id="btnSignText" class="btn btn-start flex-fill">
            <i class="fa fa-play me-1"></i> Start Animations
          </button>
          <button id="btnStop" class="btn btn-outline-danger" title="Stop & reset pose">
            <i class="fa fa-stop"></i>
          </button>
        </div>

        <div id="matchSummary" class="small text-muted mt-2"></div>
        <hr class="my-3">
        <p class="small text-muted mb-1">
          <strong>Available word signs:</strong>
          <span id="availableWords" class="text-dark">HOME, PERSON, TIME, YOU</span>
        </p>
        <a href="dictionary.php" class="btn btn-outline-primary btn-sm w-100 mt-1">
          <i class="fa fa-plus me-1"></i> Add Words / Phrases in Dictionary
        </a>
      </div>
    </div>

    <!-- Center 3D Avatar Stage -->
    <div class="col-lg-7">
      <div id="avatarCanvas" class="avatar-stage"></div>
      <div class="d-flex justify-content-between small text-muted mt-2 px-1">
        <span><i class="fa fa-mouse-pointer me-1"></i> Drag to rotate · Scroll to zoom</span>
        <span id="poseHint">Showing active Mixamo human avatar</span>
      </div>
    </div>

    <!-- Right Avatar & Speed Column -->
    <div class="col-lg-2">
      <div class="panel-card h-100">
        <h6 class="fw-bold text-center mb-2">Select Avatar</h6>
        <div id="avatarList" class="row g-2 mb-3"></div>

        <label class="form-label small fw-bold mb-1">
          Animation Speed: <span id="speedVal">0.10</span>
        </label>
        <input id="speedSlider" type="range" class="form-range mb-3" min="0.03" max="0.40" step="0.01" value="0.10">

        <label class="form-label small fw-bold mb-1">
          Pause Between Signs: <span id="pauseVal">650</span> ms
        </label>
        <input id="pauseSlider" type="range" class="form-range mb-3" min="0" max="2000" step="50" value="650">

        <button id="btnResetPose" class="btn btn-outline-secondary btn-sm w-100 mb-2">
          <i class="fa fa-refresh me-1"></i> Reset Pose
        </button>
        <a href="avatars.php" class="btn btn-outline-dark btn-sm w-100">
          <i class="fa fa-th-large me-1"></i> Full Avatar Gallery
        </a>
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

  const badge = document.getElementById("dictSourceBadge");
  badge.textContent = dict.source === "mysql" ? "MySQL Connected" : "Local Seed";
  badge.className = dict.source === "mysql" ? "badge bg-success" : "badge bg-warning text-dark";

  const wordKeys = Object.keys(dict.words || {});
  const phraseKeys = Object.keys(dict.phrases || {});
  document.getElementById("availableWords").textContent =
    [...phraseKeys, ...wordKeys].join(", ") || "None";

  const engine = new SambhavAvatarEngine.SambhavAvatar("#avatarCanvas", {
    speed: 0.10,
    pause: 650,
    dictionary: dict,
    onText: (t) => { document.getElementById("processedText").value = t; }
  });

  // Render avatar thumbnails
  const listEl = document.getElementById("avatarList");
  const activeAvatar = avatars.find(a => Number(a.is_active) === 1) || avatars[0];

  function renderThumbs(selectedSlug) {
    listEl.innerHTML = "";
    avatars.forEach((av) => {
      const col = document.createElement("div");
      col.className = "col-6 col-lg-12";
      const thumb = document.createElement("div");
      thumb.className = "bot-thumb" + (av.slug === selectedSlug ? " selected" : "");
      thumb.title = av.display_name;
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

  // Speed & pause controls
  document.getElementById("speedSlider").addEventListener("input", (e) => {
    engine.speed = parseFloat(e.target.value);
    document.getElementById("speedVal").textContent = engine.speed.toFixed(2);
  });
  document.getElementById("pauseSlider").addEventListener("input", (e) => {
    engine.pause = parseInt(e.target.value, 10);
    document.getElementById("pauseVal").textContent = engine.pause;
  });
  document.getElementById("btnResetPose").addEventListener("click", () => engine.resetPose());
  document.getElementById("btnStop").addEventListener("click", () => engine.resetPose());

  // Sign triggers
  function runSign(text) {
    const res = engine.signText(text);
    const el = document.getElementById("matchSummary");
    const m = res.matched.length ? `Matched: <strong>${res.matched.join(", ")}</strong>. ` : "";
    const f = res.fingerspelled.length ? `Fingerspelled: <em>${res.fingerspelled.join(", ")}</em>.` : "";
    el.innerHTML = m + f;
  }

  document.getElementById("btnSignText").addEventListener("click", () => {
    runSign(document.getElementById("textInput").value);
  });
  document.getElementById("btnSignSpeech").addEventListener("click", () => {
    runSign(document.getElementById("speechInput").value);
  });

  // Web Speech API (Chrome / Edge)
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  if (SpeechRec) {
    recognition = new SpeechRec();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-IN";
    recognition.onresult = (event) => {
      let transcript = "";
      for (let i = 0; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
      }
      document.getElementById("speechInput").value = transcript.trim();
    };
    recognition.onstart = () => {
      const s = document.getElementById("micState");
      s.textContent = "On";
      s.className = "badge bg-success";
    };
    recognition.onend = () => {
      const s = document.getElementById("micState");
      s.textContent = "Off";
      s.className = "badge bg-secondary";
    };
  }

  document.getElementById("btnMicOn").addEventListener("click", () => {
    if (!recognition) { alert("Speech Recognition is supported in Chrome and Edge browsers."); return; }
    try { recognition.start(); } catch (_) {}
  });
  document.getElementById("btnMicOff").addEventListener("click", () => {
    if (recognition) recognition.stop();
  });
  document.getElementById("btnMicClear").addEventListener("click", () => {
    document.getElementById("speechInput").value = "";
  });
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
