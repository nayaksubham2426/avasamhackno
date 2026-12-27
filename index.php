<?php
$pageTitle = 'ISL Avatar Toolkit';
$activePage = 'home';
include __DIR__ . '/includes/header.php';
?>

<section class="home-gradient text-white text-center px-3 py-5">
  <div class="container">
    <h1 class="display-4 fw-bold mb-3">ISL Avatar Toolkit</h1>
    <div class="divider mx-auto my-3"></div>
    <p class="lead mx-auto mb-4" style="max-width: 720px;">
      The complete Indian Sign Language (ISL) toolkit — now powered by <strong>PHP, MySQL &amp; XAMPP</strong>
      with <strong>Mixamo-rigged human 3D avatars</strong> and an expandable sentence dictionary.
    </p>
    <div class="d-flex flex-wrap justify-content-center gap-3">
      <a href="convert.php" class="btn btn-light btn-lg fw-semibold px-4">
        Launch Converter <i class="fa fa-play ms-2"></i>
      </a>
      <a href="avatars.php" class="btn btn-outline-light btn-lg px-4">
        Choose Human Avatar <i class="fa fa-user ms-2"></i>
      </a>
      <a href="dictionary.php" class="btn btn-warning btn-lg fw-semibold px-4 text-dark">
        Manage Dictionary <i class="fa fa-book ms-2"></i>
      </a>
    </div>
  </div>
</section>

<section class="py-5 bg-white">
  <div class="container text-center">
    <h2 class="section-heading">We've got everything you need!</h2>
    <div class="divider mx-auto my-3"></div>
    <p class="text-muted mx-auto mb-0" style="max-width: 740px; font-size: 1.05rem;">
      A clean, modular ISL platform designed for real human 3D signing avatars. Convert speech or text into
      live 3D gestures, expand your word and sentence dictionary directly in MySQL, learn individual signs,
      and share ISL videos — all running locally on XAMPP.
    </p>
  </div>
</section>

<section class="py-5">
  <div class="container">
    <div class="text-center mb-4">
      <h2 class="section-heading">Our Services</h2>
      <div class="divider mx-auto my-3"></div>
    </div>

    <div class="row g-4">
      <div class="col-md-4">
        <div class="card h-100 card-background rounded-4 overflow-hidden">
          <img src="assets/img/convert.png" class="card-img-top" style="height:210px; object-fit:cover;" alt="Convert to ISL">
          <div class="card-body">
            <h5 class="card-title fw-bold">Convert (Text / Speech → ISL)</h5>
            <p class="card-text text-muted">
              Type a sentence or speak through your microphone. Multi-word phrases and words play from your
              MySQL dictionary, with automatic A–Z fingerspelling fallback.
            </p>
          </div>
          <a href="convert.php" class="card-footer card-footer-style text-center py-3">
            Open Converter <i class="fa fa-arrow-right ms-1"></i>
          </a>
        </div>
      </div>

      <div class="col-md-4">
        <div class="card h-100 card-background rounded-4 overflow-hidden">
          <img src="assets/img/learn-sign.jpg" class="card-img-top" style="height:210px; object-fit:cover;" alt="Learn ISL">
          <div class="card-body">
            <h5 class="card-title fw-bold">Learn Sign &amp; Dictionary</h5>
            <p class="card-text text-muted">
              Browse all 26 ISL alphabets, original words (<code>HOME</code>, <code>PERSON</code>,
              <code>TIME</code>, <code>YOU</code>), plus any new words or phrases you add to MySQL.
            </p>
          </div>
          <a href="learn.php" class="card-footer card-footer-style text-center py-3">
            Explore Signs <i class="fa fa-arrow-right ms-1"></i>
          </a>
        </div>
      </div>

      <div class="col-md-4">
        <div class="card h-100 card-background rounded-4 overflow-hidden">
          <img src="assets/img/videos.png" class="card-img-top" style="height:210px; object-fit:cover;" alt="ISL Videos">
          <div class="card-body">
            <h5 class="card-title fw-bold">ISL Videos</h5>
            <p class="card-text text-muted">
              Create public or private ISL videos from text, speech, or <code>.txt</code> files. Stored in MySQL
              with shareable video IDs instead of MongoDB.
            </p>
          </div>
          <a href="videos.php" class="card-footer card-footer-style text-center py-3">
            Explore Videos <i class="fa fa-arrow-right ms-1"></i>
          </a>
        </div>
      </div>
    </div>
  </div>
</section>

<?php include __DIR__ . '/includes/footer.php'; ?>
