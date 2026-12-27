<?php
/**
 * XAMPP PHP NLP-to-ISL Endpoint
 * -----------------------------
 * Calls python/isl_text_processor.py so your PHP/MySQL/Python backend
 * returns structured ISL gloss, non-manual expression tags, entities,
 * ambiguity warnings, and 5-level fallback resolution.
 *
 * Usage:
 *   GET  /sambhav-avatar/api/nlp.php?text=Hello+how+are+you
 *   POST /sambhav-avatar/api/nlp.php  {"text": "I don't understand"}
 */
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');

$text = '';
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $raw = file_get_contents('php://input');
    $body = json_decode($raw, true);
    if (is_array($body) && isset($body['text'])) {
        $text = (string)$body['text'];
    } elseif (isset($_POST['text'])) {
        $text = (string)$_POST['text'];
    }
} elseif (isset($_GET['text'])) {
    $text = (string)$_GET['text'];
}

$text = trim($text);
if ($text === '') {
    echo json_encode([
        'success' => true,
        'empty' => true,
        'input' => '',
        'sequence' => [],
        'gloss' => '',
        'ambiguousWarnings' => [],
    ]);
    exit;
}

$script = realpath(__DIR__ . '/../python/isl_text_processor.py');
if (!$script || !file_exists($script)) {
    http_response_code(500);
    echo json_encode(['success' => false, 'error' => 'NLP processor script not found']);
    exit;
}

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
$cmd = 'set "PYTHONIOENCODING=utf-8" && ' . escapeshellarg($py) . ' ' . escapeshellarg($script) . ' ' . escapeshellarg($text) . ' 2>&1';
$output = shell_exec($cmd);
$decoded = json_decode((string)$output, true);

if (!is_array($decoded)) {
    http_response_code(500);
    echo json_encode(['success' => false, 'error' => 'NLP execution failed', 'raw' => $output]);
    exit;
}

$decoded['success'] = true;
echo json_encode($decoded, JSON_UNESCAPED_UNICODE);
