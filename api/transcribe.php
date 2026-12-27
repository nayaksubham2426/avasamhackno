<?php
/**
 * XAMPP Endpoint for Real-Time Multilingual Audio Transcription (EN / HI / OR / Internal Tab Audio)
 * -----------------------------------------------------------------------------------------------
 * Accepts multipart/form-data POST with field `audio` (webm/wav/ogg) and optional `lang` (auto|en|hi|or).
 * Uses the persistent local faster-whisper daemon (127.0.0.1:8765) for low-latency real-time signing,
 * and falls back cleanly to python/transcribe_audio.py if the daemon is not running.
 */
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');

if ($_SERVER['REQUEST_METHOD'] !== 'POST' || !isset($_FILES['audio'])) {
    echo json_encode(['success' => false, 'available' => false, 'error' => 'Upload audio file via POST field "audio".']);
    exit;
}

$lang = isset($_POST['lang']) ? preg_replace('/[^a-zA-Z\-]/', '', $_POST['lang']) : 'auto';
$tmpDir = sys_get_temp_dir();
$ext = pathinfo($_FILES['audio']['name'], PATHINFO_EXTENSION) ?: 'webm';
$target = $tmpDir . DIRECTORY_SEPARATOR . 'sambhav_avatar_' . uniqid() . '.' . preg_replace('/[^a-zA-Z0-9]/', '', $ext);

if (!move_uploaded_file($_FILES['audio']['tmp_name'], $target)) {
    echo json_encode(['success' => false, 'available' => false, 'error' => 'Failed to save uploaded audio chunk.']);
    exit;
}

// 1) Fast path: persistent in-memory Whisper daemon on 127.0.0.1:8765
$payload = json_encode(['path' => $target, 'lang' => $lang], JSON_UNESCAPED_SLASHES);
$ctx = stream_context_create([
    'http' => [
        'method'  => 'POST',
        'header'  => "Content-Type: application/json\r\nContent-Length: " . strlen($payload) . "\r\n",
        'content' => $payload,
        'timeout' => 25,
        'ignore_errors' => true,
    ],
]);
$daemonOut = @file_get_contents('http://127.0.0.1:8765/transcribe', false, $ctx);
if ($daemonOut !== false) {
    @unlink($target);
    $decoded = json_decode($daemonOut, true);
    if (is_array($decoded)) {
        echo json_encode($decoded, JSON_UNESCAPED_UNICODE);
        exit;
    }
}

// 2) Fallback: cold CLI script
$script = realpath(__DIR__ . '/../python/transcribe_audio.py');
$pyCandidates = [
    'C:\\Users\\DELL\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe',
    'python',
    'python3',
];
$py = 'python';
foreach ($pyCandidates as $cand) {
    if ($cand === 'python' || $cand === 'python3' || file_exists($cand)) {
        $py = $cand;
        break;
    }
}
$envPrefix = 'set "PYTHONIOENCODING=utf-8" && set "HF_HOME=C:\\Users\\DELL\\.cache\\huggingface" && ';
$cmd = $envPrefix . escapeshellarg($py) . ' ' . escapeshellarg($script) . ' ' . escapeshellarg($target) . ' ' . escapeshellarg($lang) . ' 2>&1';
$out = shell_exec($cmd);
@unlink($target);

$decoded = json_decode((string)$out, true);
if (!is_array($decoded)) {
    echo json_encode(['success' => false, 'available' => false, 'error' => 'Transcription backend error', 'raw' => $out]);
    exit;
}
echo json_encode($decoded, JSON_UNESCAPED_UNICODE);
