<?php
require_once __DIR__ . '/../config/db.php';
handle_preflight();

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

try {
    $pdo = get_db();

    if ($method === 'GET') {
        $stmt = $pdo->query('SELECT id, name, rating, message, created_at FROM feedback ORDER BY created_at DESC LIMIT 50');
        json_response(['success' => true, 'items' => $stmt->fetchAll()]);
    }

    if ($method === 'POST') {
        $body = read_json_body();
        $name = trim((string)($body['name'] ?? ''));
        $email = trim((string)($body['email'] ?? ''));
        $rating = (int)($body['rating'] ?? 5);
        $message = trim((string)($body['message'] ?? ''));

        if ($name === '' || $message === '') {
            json_response(['success' => false, 'message' => 'Name and feedback message are required.'], 400);
        }
        $rating = max(1, min(5, $rating));

        $stmt = $pdo->prepare('INSERT INTO feedback (name, email, rating, message) VALUES (?, ?, ?, ?)');
        $stmt->execute([$name, $email, $rating, $message]);

        json_response(['success' => true, 'message' => 'Thank you! Your feedback has been saved.'], 201);
    }

    json_response(['success' => false, 'message' => 'Method not allowed.'], 405);
} catch (Throwable $e) {
    json_response(['success' => false, 'message' => 'Database error: ' . $e->getMessage()], 500);
}
