<?php
require_once __DIR__ . '/../config/db.php';
handle_preflight();

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

try {
    $pdo = get_db();

    if ($method === 'GET') {
        $code = trim((string)($_GET['id'] ?? $_GET['code'] ?? ''));
        if ($code !== '') {
            $stmt = $pdo->prepare(
                'SELECT id, video_code, title, description, created_by, visibility, content, created_at
                 FROM videos WHERE video_code = ? OR id = ? LIMIT 1'
            );
            $stmt->execute([$code, is_numeric($code) ? (int)$code : -1]);
            $video = $stmt->fetch();
            if (!$video) {
                json_response(['success' => false, 'message' => 'Video not found.'], 404);
            }
            json_response(['success' => true, 'video' => $video]);
        }

        $stmt = $pdo->query(
            'SELECT id, video_code, title, description, created_by, visibility, content, created_at
             FROM videos WHERE visibility = "PUBLIC" ORDER BY created_at DESC'
        );
        $videos = $stmt->fetchAll();
        json_response(['success' => true, 'videos' => $videos]);
    }

    if ($method === 'POST') {
        $body = read_json_body();
        $title = trim((string)($body['title'] ?? ''));
        $desc = trim((string)($body['description'] ?? $body['desc'] ?? ''));
        $createdBy = trim((string)($body['created_by'] ?? $body['createdBy'] ?? ''));
        $visibility = strtoupper(trim((string)($body['visibility'] ?? $body['type'] ?? 'PUBLIC')));
        $content = trim((string)($body['content'] ?? ''));

        if ($title === '' || $desc === '' || $createdBy === '' || $content === '') {
            json_response(['success' => false, 'message' => 'Title, description, creator, and content are all required.'], 400);
        }
        if (!in_array($visibility, ['PUBLIC', 'PRIVATE'], true)) {
            $visibility = 'PUBLIC';
        }

        $videoCode = 'ISL-' . strtoupper(substr(bin2hex(random_bytes(4)), 0, 8));
        $stmt = $pdo->prepare(
            'INSERT INTO videos (video_code, title, description, created_by, visibility, content)
             VALUES (?, ?, ?, ?, ?, ?)'
        );
        $stmt->execute([$videoCode, $title, $desc, $createdBy, $visibility, $content]);

        json_response([
            'success' => true,
            'message' => 'Video created successfully!',
            'videoId' => $videoCode,
            'id' => (int)$pdo->lastInsertId(),
        ], 201);
    }

    json_response(['success' => false, 'message' => 'Method not allowed.'], 405);
} catch (Throwable $e) {
    json_response(['success' => false, 'message' => 'Database error: ' . $e->getMessage()], 500);
}
