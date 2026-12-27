<?php
/**
 * MySQL database connection for Sambhav Avatar (XAMPP defaults).
 * Update DB_USER / DB_PASS if your MySQL configuration differs.
 */

define('DB_HOST', getenv('SAMBHAV_AVATAR_DB_HOST') ?: '127.0.0.1');
define('DB_NAME', getenv('SAMBHAV_AVATAR_DB_NAME') ?: 'sambhav_avatar');
define('DB_USER', getenv('SAMBHAV_AVATAR_DB_USER') ?: 'root');
define('DB_PASS', getenv('SAMBHAV_AVATAR_DB_PASS') !== false ? getenv('SAMBHAV_AVATAR_DB_PASS') : '');
define('DB_CHARSET', 'utf8mb4');

function get_db(): PDO
{
    static $pdo = null;
    if ($pdo instanceof PDO) {
        return $pdo;
    }

    $dsn = sprintf('mysql:host=%s;dbname=%s;charset=%s', DB_HOST, DB_NAME, DB_CHARSET);
    $options = [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
    ];

    $pdo = new PDO($dsn, DB_USER, DB_PASS, $options);
    return $pdo;
}

function json_response(array $data, int $status = 200): void
{
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Access-Control-Allow-Origin: *');
    header('Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS');
    header('Access-Control-Allow-Headers: Content-Type');
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}

function handle_preflight(): void
{
    if (($_SERVER['REQUEST_METHOD'] ?? '') === 'OPTIONS') {
        json_response(['ok' => true], 200);
    }
}

function read_json_body(): array
{
    $raw = file_get_contents('php://input');
    if (!$raw) {
        return $_POST;
    }
    $decoded = json_decode($raw, true);
    return is_array($decoded) ? $decoded : [];
}
