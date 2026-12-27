</main>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.1.3/dist/js/bootstrap.bundle.min.js"></script>
<?php if (!empty($needsThree)): ?>
  <script src="assets/js/vendor/three.min.js"></script>
  <script src="assets/js/vendor/GLTFLoader.js"></script>
  <script src="assets/js/vendor/OrbitControls.js"></script>
  <script src="assets/js/animations-fallback.js"></script>
  <script src="assets/js/avatar-engine.js"></script>
<?php endif; ?>
<?php if (!empty($extraScripts)) echo $extraScripts; ?>
</body>
</html>
