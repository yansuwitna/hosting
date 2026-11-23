<?php

// Override these via Nginx fastcgi_param (HOSTING_PANEL_URL & PHPMYADMIN_BASE_URL)
// so this file works on any VPS without modifying PHP code.
$panelBaseUrl = rtrim((string) ($_SERVER['HOSTING_PANEL_URL'] ?? 'https://tkj-smkn1abang.my.id'), '/');
$pmaBaseUrl = rtrim((string) ($_SERVER['PHPMYADMIN_BASE_URL'] ?? 'https://db.tkj-smkn1abang.my.id'), '/');

// Database creation/deletion must be managed via the Hosting Panel (quota enforcement).
// MariaDB also enforces this by granting only USAGE globally and privileges per owned database.
$cfg['ShowCreateDb'] = false;
$cfg['AllowUserDropDatabase'] = false;
$cfg['UserprefsDisallow'] = ['ShowCreateDb'];

// Server 1 remains standard cookie login (username & password) for direct access.
$cfg['ServerDefault'] = 1;
$cfg['Servers'][1]['auth_type'] = 'cookie';
$cfg['Servers'][1]['host'] = 'localhost';
$cfg['Servers'][1]['verbose'] = 'Login Manual';

// Server 2 provides isolated Panel SSO without affecting manual login on Server 1.
$cfg['Servers'][2] = $cfg['Servers'][1];
$cfg['Servers'][2]['verbose'] = 'Panel SSO';
$cfg['Servers'][2]['auth_type'] = 'signon';
$cfg['Servers'][2]['SignonSession'] = 'HostingPanelPmaSSO';
$cfg['Servers'][2]['SignonCookieParams'] = [
    'lifetime' => 0,
    'path' => '/',
    'domain' => '',
    'secure' => true,
    'httponly' => true,
    'samesite' => 'Lax',
];
$cfg['Servers'][2]['SignonURL'] = $panelBaseUrl . '/akun/phpmyadmin';
$cfg['Servers'][2]['LogoutURL'] = $pmaBaseUrl . '/';
$cfg['Servers'][2]['host'] = 'localhost';
