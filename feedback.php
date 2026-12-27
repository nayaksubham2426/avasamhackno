<?php
$pageTitle = 'Feedback';
$activePage = 'feedback';
include __DIR__ . '/includes/header.php';
?>

<div class="container py-5" style="max-width: 720px;">
  <div class="text-center mb-4">
    <h1 class="section-heading">Feedback &amp; Sign Requests</h1>
    <div class="divider mx-auto my-3"></div>
    <p class="text-muted">Report sign accuracy issues or request new words/sentences to add to the ISL dictionary.</p>
  </div>

  <div class="panel-card p-4 mb-4">
    <div id="fbAlert" class="alert d-none"></div>
    <form id="fbForm">
      <div class="row g-3 mb-3">
        <div class="col-md-6">
          <label class="form-label fw-bold">Your Name</label>
          <input id="fbName" type="text" class="form-control" required>
        </div>
        <div class="col-md-6">
          <label class="form-label fw-bold">Email (optional)</label>
          <input id="fbEmail" type="email" class="form-control">
        </div>
      </div>
      <div class="mb-3">
        <label class="form-label fw-bold">Rating (1–5)</label>
        <select id="fbRating" class="form-select">
          <option value="5">5 - Excellent</option>
          <option value="4">4 - Good</option>
          <option value="3">3 - Okay</option>
          <option value="2">2 - Needs Work</option>
          <option value="1">1 - Poor</option>
        </select>
      </div>
      <div class="mb-3">
        <label class="form-label fw-bold">Message / New Words Requested</label>
        <textarea id="fbMessage" rows="4" class="form-control" required></textarea>
      </div>
      <button type="submit" class="btn btn-start w-100">Submit Feedback</button>
    </form>
  </div>
</div>

<?php
$extraScripts = <<<'HTML'
<script>
document.getElementById("fbForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const alertEl = document.getElementById("fbAlert");
  try {
    const res = await fetch("api/feedback.php", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("fbName").value.trim(),
        email: document.getElementById("fbEmail").value.trim(),
        rating: parseInt(document.getElementById("fbRating").value, 10),
        message: document.getElementById("fbMessage").value.trim()
      })
    });
    const data = await res.json();
    if (!data.success) throw new Error(data.message);
    alertEl.className = "alert alert-success";
    alertEl.textContent = data.message;
    alertEl.classList.remove("d-none");
    e.target.reset();
  } catch (err) {
    alertEl.className = "alert alert-danger";
    alertEl.textContent = "Error: " + err.message;
    alertEl.classList.remove("d-none");
  }
});
</script>
HTML;
include __DIR__ . '/includes/footer.php';
?>
