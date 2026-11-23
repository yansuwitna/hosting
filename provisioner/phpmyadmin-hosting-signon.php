<?php
declare(strict_types=1);

header('Cache-Control: no-store, private');
header('Pragma: no-cache');
header('Referrer-Policy: no-referrer');
header('X-Content-Type-Options: nosniff');

$token = $_GET['token'] ?? '';
if (!is_string($token) || !preg_match('/^[a-f0-9]{64}$/', $token)) {
    http_response_code(400);
    exit('Token SSO tidak valid atau sudah kedaluwarsa. Silakan buka kembali dari panel.');
}

$payload = json_encode(['token' => $token], JSON_THROW_ON_ERROR);
$context = stream_context_create([
    'http' => [
        'method' => 'POST',
        'header' => "Content-Type: application/json\r\nAccept: application/json\r\nConnection: close\r\n",
        'content' => $payload,
        'timeout' => 8,
        'ignore_errors' => true,
    ],
    'ssl' => [
        'verify_peer' => true,
        'verify_peer_name' => true,
        'allow_self_signed' => false,
    ],
]);

$response = @file_get_contents('https://panel.tkj-smkn1abang.my.id/api/phpmyadmin/sso/consume', false, $context);
$statusLine = $http_response_header[0] ?? '';
$credentials = is_string($response) ? json_decode($response, true) : null;
if (!preg_match('/\s2\d\d\s/', $statusLine) || !is_array($credentials)
    || !is_string($credentials['username'] ?? null) || !is_string($credentials['password'] ?? null)) {
    http_response_code(401);
    exit('Login SSO gagal. Silakan kembali ke panel dan coba lagi.');
}

$sessionName = 'HostingPanelSSO';
session_name($sessionName);
session_set_cookie_params([
    'lifetime' => 0,
    'path' => '/',
    'domain' => '.tkj-smkn1abang.my.id',
    'secure' => true,
    'httponly' => true,
    'samesite' => 'Lax',
]);
if (!session_start()) {
    http_response_code(500);
    exit('Sesi phpMyAdmin tidak dapat dibuat.');
}
session_regenerate_id(true);
$_SESSION['PMA_single_signon_user'] = $credentials['username'];
$_SESSION['PMA_single_signon_password'] = $credentials['password'];
$_SESSION['PMA_single_signon_host'] = is_string($credentials['host'] ?? null) ? $credentials['host'] : 'localhost';
session_write_close();

header('Location: /index.php', true, 303);
exit;
