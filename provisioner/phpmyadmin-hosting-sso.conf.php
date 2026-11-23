<?php

// This SSO session is separate from phpMyAdmin's own application session.
$cfg['Servers'][1]['auth_type'] = 'signon';
$cfg['Servers'][1]['SignonSession'] = 'HostingPanelSSO';
$cfg['Servers'][1]['SignonCookieParams'] = [
    'lifetime' => 0,
    'path' => '/',
    'domain' => '.tkj-smkn1abang.my.id',
    'secure' => true,
    'httponly' => true,
];
$cfg['Servers'][1]['SignonURL'] = 'https://panel.tkj-smkn1abang.my.id/login';
$cfg['Servers'][1]['LogoutURL'] = 'https://panel.tkj-smkn1abang.my.id/login';
$cfg['Servers'][1]['host'] = 'localhost';
