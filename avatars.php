<?php
$pageTitle = 'Human Mixamo Avatar Gallery | Sambhav Avatar';
$activePage = 'avatars';
$needsThree = true;
include __DIR__ . '/includes/header.php';
?>

<div class="container py-4">
  <div class="text-center mb-4">
    <h1 class="section-heading">Choose Your 3D Signing Avatar</h1>
    <div class="divider mx-auto my-3"></div>
    <p class="text-muted mx-auto" style="max-width: 720px;">
      Every human avatar below uses the <strong>exact Mixamo skeleton</strong> (<code>mixamorig*</code> bones)
      and passed a <strong>100% compatibility check</strong> across all 37 bones used by Sambhav Avatar.
      Click <strong>Set as Default</strong> to save your choice in MySQL.
    </p>
  </div>

  <div id="avatarNotice" class="alert d-none"></div>
  <div id="galleryGrid" class="row g-4 mb-4"></div>

  <div class="panel-card">
    <div class="d-flex justify-content-between align-items-center mb-2">
      <h5 class="fw-bold mb-0"><i class="fa fa-cube me-1 text-primary"></i> Live 3D Inspector</h5>
      <div class="d-flex gap-2">
        <button id="btnTestSign" class="btn btn-start btn-sm">
          <i class="fa fa-play me-1"></i> Test "HOME" Sign
        </button>
        <button id="btnReset" class="btn btn-outline-secondary btn-sm">Reset Pose</button>
      </div>
    </div>
    <div id="inspectorCanvas" class="avatar-stage" style="height: 480px;"></div>
  </div>
</div>

<?php
$extraScripts = <<<'HTML'
<script>
document.addEventListener("DOMContentLoaded", async () => {
  const dict = await SambhavAvatarEngine.fetchDictionary();
  let avatars = await SambhavAvatarEngine.fetchAvatars();

  const engine = new SambhavAvatarEngine.SambhavAvatar("#inspectorCanvas", {
    speed: 0.10,
    pause: 600,
    dictionary: dict
  });

  function notify(msg, type = "success") {
    const el = document.getElementById("avatarNotice");
    el.className = `alert alert-${type}`;
    el.textContent = msg;
    el.classList.remove("d-none");
  }

  function renderGallery() {
    const grid = document.getElementById("galleryGrid");
    grid.innerHTML = "";
    avatars.forEach((av) => {
      const col = document.createElement("div");
      col.className = "col-sm-6 col-lg-4";
      const isActive = Number(av.is_active) === 1;
      col.innerHTML = `
        <div class="card h-100 shadow-sm avatar-gallery-card ${isActive ? 'border-success border-2' : ''}">
          <img src="${av.preview_image}" alt="${av.display_name}" onerror="this.src='assets/img/avatar_megan.png'">
          <div class="card-body">
            <div class="d-flex justify-content-between align-items-start mb-1">
              <h5 class="card-title fw-bold mb-0">${av.display_name}</h5>
              ${isActive ? '<span class="badge bg-success">Default</span>' : ''}
            </div>
            <span class="badge ${Number(av.is_human) === 1 ? 'bg-primary' : 'bg-secondary'} mb-2">${av.gender_style}</span>
            <p class="small text-muted mb-0">${av.description || 'Mixamo-rigged 3D avatar compatible with all Sambhav Avatar animations.'}</p>
          </div>
          <div class="card-footer bg-white d-flex gap-2">
            <button class="btn btn-outline-primary btn-sm flex-fill btn-inspect">
              <i class="fa fa-eye me-1"></i> Preview 3D
            </button>
            <button class="btn btn-start btn-sm flex-fill btn-set-default" ${isActive ? 'disabled' : ''}>
              <i class="fa fa-check me-1"></i> ${isActive ? 'Active' : 'Set as Default'}
            </button>
          </div>
        </div>
      `;
      col.querySelector(".btn-inspect").addEventListener("click", () => {
        engine.loadAvatar(av.model_path, av.display_name);
        document.getElementById("inspectorCanvas").scrollIntoView({ behavior: "smooth", block: "center" });
      });
      col.querySelector(".btn-set-default").addEventListener("click", async () => {
        try {
          const res = await fetch("api/avatars.php", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ slug: av.slug })
          });
          const data = await res.json();
          if (!data.success) throw new Error(data.message);
          avatars = avatars.map(x => ({ ...x, is_active: x.slug === av.slug ? 1 : 0 }));
          renderGallery();
          notify(`"${av.display_name}" is now your default avatar across all pages!`);
        } catch (e) {
          notify("Could not update default in MySQL (start XAMPP): " + e.message, "warning");
        }
      });
      grid.appendChild(col);
    });
  }

  renderGallery();
  const initial = avatars.find(a => Number(a.is_active) === 1) || avatars[0];
  await engine.loadAvatar(initial.model_path, initial.display_name);

  document.getElementById("btnTestSign").addEventListener("click", () => engine.playSingle("HOME", "WORD"));
  document.getElementById("btnReset").addEventListener("click", () => engine.resetPose());
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
