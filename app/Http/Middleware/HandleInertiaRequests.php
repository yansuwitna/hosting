<?php

namespace App\Http\Middleware;

use Illuminate\Http\Request;
use Inertia\Middleware;

class HandleInertiaRequests extends Middleware
{
    protected $rootView = 'app';

    public function share(Request $request): array
    {
        return [
            ...parent::share($request),
            'auth' => [
                'user' => $request->user()?->only('id', 'name', 'email', 'role'),
            ],
            'hostingDomain' => config('hosting.domain'),
            'flash' => [
                'status' => fn () => $request->session()->get('status'),
                'createdCredentials' => fn () => $request->session()->get('created_credentials'),
            ],
        ];
    }
}
