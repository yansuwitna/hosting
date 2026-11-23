<?php

namespace App\Console\Commands;

use App\Models\AdminAccount;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Validator;

class CreateAdmin extends Command
{
    protected $signature = 'hosting:create-admin {username} {name} {email}';

    protected $description = 'Create or promote a panel administrator';

    public function handle(): int
    {
        $username = strtolower((string) $this->argument('username'));
        $name = (string) $this->argument('name');
        $email = strtolower((string) $this->argument('email'));
        $password = $this->secret('Admin password (minimum 12 characters)');
        $confirmation = $this->secret('Confirm admin password');

        $validator = Validator::make([
            'username' => $username,
            'email' => $email,
            'name' => $name,
            'password' => $password,
        ], [
            'username' => ['required', 'string', 'max:50', 'regex:/^[a-zA-Z0-9_][a-zA-Z0-9_.-]{2,49}$/'],
            'email' => ['required', 'email', 'max:100'],
            'name' => ['required', 'string', 'max:120'],
            'password' => ['required', 'string', 'min:12'],
        ]);

        if ($validator->fails() || ! is_string($password) || ! hash_equals((string) $password, (string) $confirmation)) {
            $this->error($validator->errors()->first() ?: 'Password confirmation does not match.');

            return self::FAILURE;
        }

        AdminAccount::query()->updateOrCreate(
            ['username' => $username],
            [
                'nama' => $name,
                'email' => $email,
                'password' => Hash::make($password),
            ],
        );

        $this->info("Administrator {$username} is ready.");

        return self::SUCCESS;
    }
}
