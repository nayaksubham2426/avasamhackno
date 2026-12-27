<?php
$pageTitle = $pageTitle ?? 'ISL Avatar';
$activePage = $activePage ?? 'home';
$needsThree = $needsThree ?? false;
?>
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title><?= htmlspecialchars($pageTitle) ?></title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css" rel="stylesheet">
  <link href="assets/css/app.css" rel="stylesheet">
</head>
<body>
<nav class="navbar navbar-expand-lg navbar-dark bg-dark fixed-top shadow-sm">
  <div class="container-fluid px-3">
    <a class="navbar-brand fw-bold" href="index.php">ISL Avatar</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#mainNav" aria-controls="mainNav" aria-expanded="false" aria-label="Toggle navigation">
      <span class="navbar-toggler-icon"></span>
    </button>
    <div class="collapse navbar-collapse" id="mainNav">
      <ul class="navbar-nav ms-auto mb-2 mb-lg-0">
        <li class="nav-item"><a class="nav-link <?= $activePage === 'convert' ? 'active' : '' ?>" href="convert.php">Convert</a></li>
        <li class="nav-item"><a class="nav-link <?= $activePage === 'learn' ? 'active' : '' ?>" href="learn.php">A–Z</a></li>
        <li class="nav-item"><a class="nav-link <?= $activePage === 'dictionary' ? 'active' : '' ?>" href="dictionary.php">Dictionary</a></li>
        <li class="nav-item"><a class="nav-link <?= $activePage === 'videos' ? 'active' : '' ?>" href="videos.php">Videos</a></li>
      </ul>
    </div>
  </div>
</nav>
<main class="page-wrapper">
