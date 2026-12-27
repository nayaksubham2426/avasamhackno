<?php
$pageTitle = 'Dictionary Manager & Live 3D Tester';
$activePage = 'dictionary';
$needsThree = true;
include __DIR__ . '/includes/header.php';
?>

<div class="container-fluid py-3 px-3">
  <div class="row g-3">
    <!-- Left: Add / Edit Word or Phrase Form -->
    <div class="col-lg-4">
      <div class="panel-card">
        <div class="d-flex justify-content-between align-items-center mb-2">
          <h5 class="fw-bold mb-0"><i class="fa fa-book me-1 text-primary"></i> Dictionary Editor</h5>
          <span id="dbStatus" class="badge bg-secondary">Checking DB…</span>
        </div>
        <p class="small text-muted mb-3">
          Add or edit ISL alphabets, words, or full phrases stored in MySQL. Click
          <strong>Preview on Avatar</strong> to test the exact motion before saving!
        </p>

        <input type="hidden" id="entryId" value="0">
        <div class="row g-2 mb-2">
          <div class="col-7">
            <label class="form-label small fw-bold mb-1">Term / Word / Phrase</label>
            <input id="entryTerm" type="text" class="form-control form-control-sm" placeholder="e.g. HELLO or THANK YOU">
          </div>
          <div class="col-5">
            <label class="form-label small fw-bold mb-1">Category</label>
            <select id="entryCategory" class="form-select form-select-sm">
              <option value="WORD">WORD</option>
              <option value="PHRASE">PHRASE</option>
              <option value="ALPHABET">ALPHABET</option>
            </select>
          </div>
        </div>

        <div class="mb-2">
          <label class="form-label small fw-bold mb-1">Description</label>
          <input id="entryDesc" type="text" class="form-control form-control-sm" placeholder="Short explanation of the sign">
        </div>

        <div class="form-check mb-2">
          <input id="entryVerified" class="form-check-input" type="checkbox">
          <label class="form-check-label small" for="entryVerified">Mark as visually verified</label>
        </div>

        <div class="mb-2">
          <label class="form-label small fw-bold mb-1">
            Keyframes JSON
            <span class="text-muted fw-normal">([[["bone","rotation","axis",radians,"+"/"-"]]])</span>
          </label>
          <textarea id="entryKeyframes" class="form-control keyframe-editor" spellcheck="false">[
  [
    ["mixamorigRightArm", "rotation", "z", 1.05, "+"],
    ["mixamorigRightForeArm", "rotation", "y", 1.0, "-"]
  ],
  [
    ["mixamorigRightArm", "rotation", "z", 1.05, "+"],
    ["mixamorigRightForeArm", "rotation", "y", 2.09, "+"]
  ]
]</textarea>
        </div>

        <div id="formAlert" class="alert py-2 small d-none"></div>

        <div class="d-flex flex-wrap gap-2">
          <button id="btnPreview" class="btn btn-info text-white btn-sm flex-fill fw-semibold">
            <i class="fa fa-play me-1"></i> Preview on Avatar
          </button>
          <button id="btnSave" class="btn btn-start btn-sm flex-fill">
            <i class="fa fa-save me-1"></i> Save to MySQL
          </button>
          <button id="btnNew" class="btn btn-outline-secondary btn-sm">Clear</button>
        </div>
      </div>
    </div>

    <!-- Center: Live 3D Avatar Preview -->
    <div class="col-lg-5">
      <div id="avatarCanvas" class="avatar-stage" style="height: 560px;"></div>
      <div class="d-flex justify-content-between align-items-center mt-2">
        <button id="btnResetPose" class="btn btn-outline-secondary btn-sm">
          <i class="fa fa-refresh me-1"></i> Reset Pose
        </button>
        <div class="d-flex align-items-center gap-2">
          <label class="small text-muted mb-0">Speed:</label>
          <input id="speedSlider" type="range" class="form-range" style="width:120px;" min="0.03" max="0.35" step="0.01" value="0.08">
        </div>
      </div>
    </div>

    <!-- Right: Saved Dictionary List -->
    <div class="col-lg-3">
      <div class="panel-card" style="max-height: 610px; overflow-y: auto;">
        <h6 class="fw-bold mb-2">Saved Signs (<span id="entryCount">0</span>)</h6>
        <input id="searchBox" type="text" class="form-control form-control-sm mb-2" placeholder="Search word or phrase…">
        <div id="entriesList" class="list-group list-group-flush small"></div>
      </div>
    </div>
  </div>
</div>

<?php
$extraScripts = <<<'HTML'
<script>
document.addEventListener("DOMContentLoaded", async () => {
  let dict = await SambhavAvatarEngine.fetchDictionary();
  const avatars = await SambhavAvatarEngine.fetchAvatars();
  const activeAvatar = avatars.find(a => Number(a.is_active) === 1) || avatars[0];

  const dbStatus = document.getElementById("dbStatus");
  dbStatus.textContent = dict.source === "mysql" ? "MySQL Connected" : "Read-only Seed (Start XAMPP)";
  dbStatus.className = dict.source === "mysql" ? "badge bg-success" : "badge bg-warning text-dark";

  const engine = new SambhavAvatarEngine.SambhavAvatar("#avatarCanvas", {
    speed: 0.08,
    pause: 500,
    dictionary: dict
  });
  await engine.loadAvatar(activeAvatar.model_path, activeAvatar.display_name);

  function showAlert(msg, type = "success") {
    const el = document.getElementById("formAlert");
    el.className = `alert alert-${type} py-2 small`;
    el.textContent = msg;
    el.classList.remove("d-none");
  }

  function buildFlatItems() {
    if (dict.items && dict.items.length) return dict.items.filter(i => i.term !== "DEFAULT_POSE");
    const list = [];
    Object.entries(dict.words || {}).forEach(([term, kf]) => list.push({ id: 0, term, category: "WORD", description: "Original Sambhav Avatar word", keyframes: kf, is_verified: 1 }));
    Object.entries(dict.alphabets || {}).forEach(([term, kf]) => list.push({ id: 0, term, category: "ALPHABET", description: "ISL Alphabet", keyframes: kf, is_verified: 1 }));
    return list;
  }

  function renderList(filter = "") {
    const items = buildFlatItems().filter(i =>
      i.term.toLowerCase().includes(filter.toLowerCase()) ||
      (i.description || "").toLowerCase().includes(filter.toLowerCase())
    );
    document.getElementById("entryCount").textContent = items.length;
    const container = document.getElementById("entriesList");
    container.innerHTML = "";

    items.forEach((item) => {
      const row = document.createElement("div");
      row.className = "list-group-item px-1 py-2 d-flex justify-content-between align-items-center";
      const badgeClass = item.category === "PHRASE" ? "bg-purple" : (item.category === "WORD" ? "bg-success" : "bg-primary");
      const badgeStyle = item.category === "PHRASE" ? "background:#7c3aed;" : "";
      row.innerHTML = `
        <div class="me-2 text-truncate">
          <div class="fw-bold">${item.term} ${item.is_verified == 1 ? '<i class="fa fa-check-circle text-success"></i>' : ''}</div>
          <span class="badge ${badgeClass}" style="${badgeStyle} font-size:0.65rem;">${item.category}</span>
        </div>
        <div class="btn-group btn-group-sm">
          <button class="btn btn-outline-info btn-play" title="Play"><i class="fa fa-play"></i></button>
          <button class="btn btn-outline-primary btn-edit" title="Edit"><i class="fa fa-pencil"></i></button>
          ${item.id ? '<button class="btn btn-outline-danger btn-del" title="Delete"><i class="fa fa-trash"></i></button>' : ''}
        </div>
      `;
      row.querySelector(".btn-play").addEventListener("click", () => {
        engine.stop();
        engine.enqueueKeyframes(item.keyframes, item.term + " ");
      });
      row.querySelector(".btn-edit").addEventListener("click", () => {
        document.getElementById("entryId").value = item.id || 0;
        document.getElementById("entryTerm").value = item.term;
        document.getElementById("entryCategory").value = item.category;
        document.getElementById("entryDesc").value = item.description || "";
        document.getElementById("entryVerified").checked = Number(item.is_verified) === 1;
        document.getElementById("entryKeyframes").value = JSON.stringify(item.keyframes, null, 2);
      });
      const delBtn = row.querySelector(".btn-del");
      if (delBtn) {
        delBtn.addEventListener("click", async () => {
          if (!confirm(`Delete "${item.term}" from dictionary?`)) return;
          const res = await fetch(`api/dictionary.php?id=${item.id}`, { method: "DELETE" });
          const data = await res.json();
          if (data.success) {
            dict = await SambhavAvatarEngine.fetchDictionary();
            engine.dictionary = dict;
            renderList(document.getElementById("searchBox").value);
            showAlert(`Deleted ${item.term}.`, "warning");
          } else {
            showAlert(data.message || "Delete failed.", "danger");
          }
        });
      }
      container.appendChild(row);
    });
  }

  renderList();
  document.getElementById("searchBox").addEventListener("input", (e) => renderList(e.target.value));
  document.getElementById("speedSlider").addEventListener("input", (e) => { engine.speed = parseFloat(e.target.value); });
  document.getElementById("btnResetPose").addEventListener("click", () => engine.resetPose());

  document.getElementById("btnPreview").addEventListener("click", () => {
    try {
      const frames = JSON.parse(document.getElementById("entryKeyframes").value);
      engine.stop();
      engine.enqueueKeyframes(frames, (document.getElementById("entryTerm").value || "PREVIEW").toUpperCase());
      showAlert("Playing preview on 3D avatar.", "info");
    } catch (e) {
      showAlert("Invalid JSON keyframes: " + e.message, "danger");
    }
  });

  document.getElementById("btnSave").addEventListener("click", async () => {
    const term = document.getElementById("entryTerm").value.trim().toUpperCase();
    const category = document.getElementById("entryCategory").value;
    const description = document.getElementById("entryDesc").value.trim();
    const is_verified = document.getElementById("entryVerified").checked ? 1 : 0;
    const id = parseInt(document.getElementById("entryId").value, 10) || 0;
    let keyframes;
    try {
      keyframes = JSON.parse(document.getElementById("entryKeyframes").value);
    } catch (e) {
      showAlert("Invalid JSON keyframes: " + e.message, "danger");
      return;
    }

    try {
      const res = await fetch("api/dictionary.php", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id, term, category, description, is_verified, keyframes })
      });
      const data = await res.json();
      if (!data.success) throw new Error(data.message || "Save failed");
      showAlert(data.message || "Saved to MySQL!", "success");
      dict = await SambhavAvatarEngine.fetchDictionary();
      engine.dictionary = dict;
      renderList(document.getElementById("searchBox").value);
    } catch (e) {
      showAlert("Could not save (is XAMPP MySQL running?): " + e.message, "danger");
    }
  });

  document.getElementById("btnNew").addEventListener("click", () => {
    document.getElementById("entryId").value = "0";
    document.getElementById("entryTerm").value = "";
    document.getElementById("entryDesc").value = "";
    document.getElementById("entryVerified").checked = false;
  });
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
