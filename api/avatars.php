<?php
require_once __DIR__ . '/../config/db.php';
handle_preflight();

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

try {
    $pdo = get_db();

    if ($method === 'GET') {
        $stmt = $pdo->query(
            'SELECT id, slug, display_name, gender_style, model_path, preview_image, description, camera_y, camera_z, is_active, is_human
             FROM avatars ORDER BY is_active DESC, is_human DESC, display_name ASC'
        );
        json_response(['success' => true, 'avatars' => $stmt->fetchAll()]);
    }

    if ($method === 'POST') {
        $body = read_json_body();
        $slug = trim((string)($body['slug'] ?? ''));
        if ($slug === '') {
            json_response(['success' => false, 'message' => 'Avatar slug is required.'], 400);
        }

        $pdo->beginTransaction();
        $check = $pdo->prepare('SELECT id FROM avatars WHERE slug = ? LIMIT 1');
        $check->execute([$slug]);
        if (!$check->fetch()) {
            $pdo->rollBack();
            json_response(['success' => false, 'message' => 'Avatar not found.'], 404);
        }

        $pdo->exec('UPDATE avatars SET is_active = 0');
        $upd = $pdo->prepare('UPDATE avatars SET is_active = 1 WHERE slug = ?');
        $upd->execute([$slug]);
        $pdo->commit();

        json_response(['success' => true, 'message' => 'Default avatar updated.', 'slug' => $slug]);
    }

    json_response(['success' => false, 'message' => 'Method not allowed.'], 405);
} catch (Throwable $e) {
    if (isset($pdo) && $pdo instanceof PDO && $pdo->inTransaction()) {
        $pdo->rollBack();
    }
    json_response(['success' => false, 'message' => 'Database error: ' . $e->getMessage()], 500);
}
