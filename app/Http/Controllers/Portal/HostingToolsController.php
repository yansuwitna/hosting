<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingDatabase;
use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class HostingToolsController extends Controller
{
    public function phpMyAdmin(Request $request): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/PhpMyAdmin', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'databases' => HostingDatabase::query()->where('username', $user->username)->get(['id', 'database_name', 'database_username', 'created_at']),
            'url' => config('hosting.phpmyadmin_url'),
            'ssoReady' => false,
        ]);
    }

    public function terminal(Request $request): Response
    {
        return Inertia::render('Portal/Terminal', [
            'user' => $request->user('portal')->only('username', 'nama', 'email', 'status'),
            'terminalReady' => false,
        ]);
    }
}
