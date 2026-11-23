<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\PortalUser;
use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class AdminDashboardController extends Controller
{
    public function __invoke(Request $request): Response
    {
        $users = PortalUser::query();

        return Inertia::render('Admin/Dashboard', [
            'admin' => $request->user('admin')->only('username', 'nama', 'email'),
            'stats' => [
                'total' => (clone $users)->count(),
                'active' => (clone $users)->where('status', 'aktif')->count(),
                'inactive' => (clone $users)->where('status', 'nonaktif')->count(),
                'thisMonth' => (clone $users)->where('created_at', '>=', now()->startOfMonth())->count(),
            ],
            'recentUsers' => (clone $users)->select(['username', 'nama', 'email', 'status', 'created_at'])
                ->latest()->limit(5)->get(),
        ]);
    }
}
