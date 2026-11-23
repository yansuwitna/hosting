<?php

namespace Database\Seeders;

use App\Models\AdminAccount;
use Illuminate\Database\Seeder;
use RuntimeException;

class AdminSeeder extends Seeder
{
    public function run(): void
    {
        $password = config('hosting.admin_seed_password');

        if (! is_string($password) || mb_strlen($password) < 12) {
            throw new RuntimeException('Set ADMIN_SEED_PASSWORD in .env to a unique password with at least 12 characters before seeding.');
        }

        $admin = AdminAccount::query()->firstOrCreate(
            ['username' => config('hosting.admin_seed_username')],
            [
                'nama' => config('hosting.admin_seed_name'),
                'email' => config('hosting.admin_seed_email'),
                'password' => $password,
            ],
        );

        $this->command?->info('Admin login ready: '.$admin->username.' (use the password configured in ADMIN_SEED_PASSWORD).');
    }
}
