<?php

return [
    'domain' => env('HOSTING_DOMAIN', 'tkj-smkn1abang.my.id'),
    'root_domains' => array_values(array_filter(array_map(
        'trim',
        explode(',', env('HOSTING_ROOT_DOMAINS', env('HOSTING_DOMAIN', 'tkj-smkn1abang.my.id'))),
    ))),
    'provisioner_socket' => env('PROVISIONER_SOCKET', '/run/hosting-provisioner.sock'),
    'user_root' => env('HOSTING_ROOT', '/srv/hosting'),
    'public_root' => env('HOSTING_PUBLIC_ROOT', '/home'),
    'phpmyadmin_url' => env('PHPMYADMIN_URL', 'https://db.tkj-smkn1abang.my.id'),
    'admin_seed_username' => env('ADMIN_SEED_USERNAME', 'admin'),
    'admin_seed_name' => env('ADMIN_SEED_NAME', 'Administrator'),
    'admin_seed_email' => env('ADMIN_SEED_EMAIL', 'admin@example.test'),
    'admin_seed_password' => env('ADMIN_SEED_PASSWORD'),
];
