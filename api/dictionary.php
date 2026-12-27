<?php
require_once __DIR__ . '/../config/db.php';
handle_preflight();

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';

try {
    $pdo = get_db();

    if ($method === 'GET') {
        $id = isset($_GET['id']) ? (int)$_GET['id'] : 0;
        $category = isset($_GET['category']) ? strtoupper(trim($_GET['category'])) : '';
        $search = isset($_GET['q']) ? trim($_GET['q']) : '';

        if ($id > 0) {
            $stmt = $pdo->prepare('SELECT * FROM sign_dictionary WHERE id = ?');
            $stmt->execute([$id]);
            $row = $stmt->fetch();
            if (!$row) {
                json_response(['success' => false, 'message' => 'Sign entry not found.'], 404);
            }
            $row['keyframes'] = json_decode($row['keyframes_json'], true) ?: [];
            json_response(['success' => true, 'item' => $row]);
        }

        $sql = 'SELECT id, term, category, description, keyframes_json, is_verified, created_at, updated_at FROM sign_dictionary WHERE 1=1';
        $params = [];

        if (in_array($category, ['ALPHABET', 'WORD', 'PHRASE'], true)) {
            $sql .= ' AND category = ?';
            $params[] = $category;
        }
        if ($search !== '') {
            $sql .= ' AND (term LIKE ? OR description LIKE ?)';
            $params[] = '%' . $search . '%';
            $params[] = '%' . $search . '%';
        }
        $sql .= ' ORDER BY FIELD(category, "PHRASE", "WORD", "ALPHABET"), term ASC';

        $stmt = $pdo->prepare($sql);
        $stmt->execute($params);
        $rows = $stmt->fetchAll();

        foreach ($rows as &$r) {
            $r['keyframes'] = json_decode($r['keyframes_json'], true) ?: [];
            unset($r['keyframes_json']);
        }
        unset($r);

        json_response(['success' => true, 'count' => count($rows), 'items' => $rows]);
    }

    if ($method === 'POST') {
        $body = read_json_body();
        $id = isset($body['id']) ? (int)$body['id'] : 0;
        $term = strtoupper(trim((string)($body['term'] ?? '')));
        $category = strtoupper(trim((string)($body['category'] ?? 'WORD')));
        $description = trim((string)($body['description'] ?? ''));
        $isVerified = !empty($body['is_verified']) ? 1 : 0;
        $keyframes = $body['keyframes'] ?? null;

        if ($term === '') {
            json_response(['success' => false, 'message' => 'Term / word / phrase is required.'], 400);
        }
        if (!in_array($category, ['ALPHABET', 'WORD', 'PHRASE'], true)) {
            json_response(['success' => false, 'message' => 'Category must be ALPHABET, WORD, or PHRASE.'], 400);
        }

        if (is_string($keyframes)) {
            $decoded = json_decode($keyframes, true);
            if (!is_array($decoded)) {
                json_response(['success' => false, 'message' => 'Invalid JSON format for keyframes.'], 400);
            }
            $keyframes = $decoded;
        }
        if (!is_array($keyframes) || count($keyframes) === 0) {
            json_response(['success' => false, 'message' => 'Keyframes must be a non-empty JSON array of steps.'], 400);
        }

        $kfJson = json_encode($keyframes, JSON_UNESCAPED_UNICODE);

        if ($id > 0) {
            $stmt = $pdo->prepare(
                'UPDATE sign_dictionary SET term = ?, category = ?, description = ?, keyframes_json = ?, is_verified = ? WHERE id = ?'
            );
            $stmt->execute([$term, $category, $description, $kfJson, $isVerified, $id]);
            json_response(['success' => true, 'message' => 'Dictionary entry updated.', 'id' => $id]);
        }

        $stmt = $pdo->prepare(
            'INSERT INTO sign_dictionary (term, category, description, keyframes_json, is_verified)
             VALUES (?, ?, ?, ?, ?)
             ON DUPLICATE KEY UPDATE description = VALUES(description), keyframes_json = VALUES(keyframes_json), is_verified = VALUES(is_verified)'
        );
        $stmt->execute([$term, $category, $description, $kfJson, $isVerified]);
        $newId = (int)$pdo->lastInsertId();

        json_response(['success' => true, 'message' => "Saved '$term' to dictionary.", 'id' => $newId], 201);
    }

    if ($method === 'DELETE') {
        $id = isset($_GET['id']) ? (int)$_GET['id'] : 0;
        if ($id <= 0) {
            $body = read_json_body();
            $id = isset($body['id']) ? (int)$body['id'] : 0;
        }
        if ($id <= 0) {
            json_response(['success' => false, 'message' => 'Valid id is required.'], 400);
        }
        $stmt = $pdo->prepare('DELETE FROM sign_dictionary WHERE id = ? AND term <> "DEFAULT_POSE"');
        $stmt->execute([$id]);
        json_response(['success' => true, 'message' => 'Entry deleted.']);
    }

    json_response(['success' => false, 'message' => 'Method not allowed.'], 405);
} catch (Throwable $e) {
    json_response(['success' => false, 'message' => 'Database error: ' . $e->getMessage()], 500);
}
