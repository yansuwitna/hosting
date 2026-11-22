<?php

namespace App\Console\Commands;

use App\Models\User;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Validator;

class CreateAdmin extends Command
{
    protected $signature = 'hosting:create-admin {email} {name}';

    protected $description = 'Create or promote a panel administrator';

    public function handle(): int
    {
        $email = strtolower((string) $this->argument('email'));
        $name = (string) $this->argument('name');
        $password = $this->secret('Admin password (minimum 12 characters)');
        $confirmation = $this->secret('Confirm admin password');

        $validator = Validator::make([
            'email' => $email,
            'name' => $name,
            'password' => $password,
        ], [
            'email' => ['required', 'email', 'max:190'],
            'name' => ['required', 'string', 'max:120'],
            'password' => ['required', 'string', 'min:12'],
        ]);

        if ($validator->fails() || ! is_string($password) || ! hash_equals((string) $password, (string) $confirmation)) {
            $this->error($validator->errors()->first() ?: 'Password confirmation does not match.');

            return self::FAILURE;
        }

        User::query()->updateOrCreate(
            ['email' => $email],
            [
                'name' => $name,
                'password' => Hash::make($password),
                'role' => 'admin',
                'password_reset_required' => false,
            ],
        );

        $this->info("Administrator {$email} is ready.");

        return self::SUCCESS;
    }
}
