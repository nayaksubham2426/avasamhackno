<?php
/**
 * XAMPP Proxy Endpoint for the Offline Trained Python ML NLP Server (127.0.0.1:8766)
 * -----------------------------------------------------------------------------------
 * Accepts JSON or form POST { text, lang } and returns calibrated ISL concept prediction,
 * top-3 probabilities, OOV flag, back-translation text (for TTS verification), and latency ms.
 */
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    echo json_encode(['success' => false, 'available' => false, 'error' => 'Use POST with JSON body { text, lang }.']);
    exit;
}

$raw = file_get_contents('php://input');
$data = json_decode($raw ?: '', true);
if (!is_array($data)) {
    $data = [
        'text' => $_POST['text'] ?? '',
        'lang' => $_POST['lang'] ?? 'auto',
    ];
}

$payload = json_encode([
    'text' => (string)($data['text'] ?? ''),
    'lang' => preg_replace('/[^a-zA-Z\-]/', '', (string)($data['lang'] ?? 'auto')),
], JSON_UNESCAPED_UNICODE);

$ctx = stream_context_create([
    'http' => [
        'method'  => 'POST',
        'header'  => "Content-Type: application/json\r\nContent-Length: " . strlen($payload) . "\r\n",
        'content' => $payload,
        'timeout' => 3,
        'ignore_errors' => true,
    ],
]);

$resp = @file_get_contents('http://127.0.0.1:8766/predict', false, $ctx);
if ($resp === false) {
    echo json_encode(['success' => false, 'available' => false, 'error' => 'NLP server offline (start python python/nlp_server.py).']);
    exit;
}

echo $resp;
