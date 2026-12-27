<?php
$pageTitle = 'Explore ISL Videos';
$activePage = 'videos';
include __DIR__ . '/includes/header.php';
?>

<section class="text-white py-5" style="background: linear-gradient(120deg, #0b1648, #1649c6);">
  <div class="container text-center">
    <h1 class="display-5 fw-bold mb-2">Explore ISL Videos</h1>
    <p class="lead mx-auto mb-0" style="max-width: 720px;">
      Create public or private ISL videos stored in MySQL, share them with a unique video ID,
      or browse community videos below.
    </p>
  </div>
</section>

<div class="container py-5">
  <div class="row g-4 mb-5">
    <div class="col-md-6">
      <div class="panel-card h-100 text-center p-4">
        <h3 class="section-heading">Create a New Video</h3>
        <div class="divider mx-auto my-3"></div>
        <p class="text-muted">Provide content via text, speech, or a <code>.txt</code> file and get a shareable Video ID instantly.</p>
        <a href="create-video.php" class="btn btn-primary mt-2">
          <i class="fa fa-plus-circle me-1"></i> Create Your Own Video
        </a>
      </div>
    </div>

    <div class="col-md-6">
      <div class="panel-card h-100 p-4">
        <h3 class="section-heading text-center">Open Video by ID</h3>
        <div class="divider mx-auto my-3"></div>
        <form action="video.php" method="GET" class="mt-3">
          <div class="input-group">
            <input type="text" name="id" class="form-control" placeholder="e.g. DEMO-ISL-001" required>
            <button type="submit" class="btn btn-start">
              Open <i class="fa fa-play ms-1"></i>
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>

  <div class="text-center mb-4">
    <h3 class="section-heading">Public Video Feed</h3>
    <div class="divider mx-auto my-3"></div>
  </div>

  <div id="videoFeed" class="row g-4"></div>
  <div id="emptyNotice" class="alert alert-info text-center d-none">
    No public videos found yet (or XAMPP MySQL is not started yet). Create your first video!
  </div>
</div>

<?php
$extraScripts = <<<'HTML'
<script>
document.addEventListener("DOMContentLoaded", async () => {
  const feed = document.getElementById("videoFeed");
  const empty = document.getElementById("emptyNotice");
  try {
    const res = await fetch("api/videos.php", { cache: "no-store" });
    const data = await res.json();
    if (!data.success || !data.videos || !data.videos.length) {
      empty.classList.remove("d-none");
      return;
    }
    data.videos.forEach((v) => {
      const col = document.createElement("div");
      col.className = "col-md-6 col-lg-4";
      col.innerHTML = `
        <div class="card h-100 shadow-sm">
          <div class="card-body">
            <div class="d-flex justify-content-between align-items-start mb-2">
              <h5 class="card-title fw-bold mb-0">${v.title}</h5>
              <span class="badge bg-primary">${v.video_code}</span>
            </div>
            <p class="small text-muted mb-2">${v.description}</p>
            <p class="small mb-0"><strong>By:</strong> ${v.created_by}</p>
          </div>
          <a href="video.php?id=${encodeURIComponent(v.video_code)}" class="card-footer card-footer-style text-center">
            Watch ISL Video <i class="fa fa-play ms-1"></i>
          </a>
        </div>
      `;
      feed.appendChild(col);
    });
  } catch (e) {
    empty.classList.remove("d-none");
  }
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
