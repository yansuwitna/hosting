<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class DashboardController extends Controller
{
    public function __invoke(Request $request): Response
    {
        $user = $request->user();
        $accounts = $user->role === 'admin'
            ? \App\Models\HostingAccount::query()->count()
            : $user->hostingAccounts()->count();

        return Inertia::render('Dashboard', [
            'user' => $user->only('name', 'email', 'role'),
            'accountCount' => $accounts,
        ]);
    }
}
