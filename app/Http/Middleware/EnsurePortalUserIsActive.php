<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Symfony\Component\HttpFoundation\Response;

class EnsurePortalUserIsActive
{
    public function handle(Request $request, Closure $next): Response
    {
        $user = $request->user('portal');

        if ($user && $user->status !== 'aktif') {
            Auth::guard('portal')->logout();
            $request->session()->invalidate();
            $request->session()->regenerateToken();

            if ($request->expectsJson() && ! $request->header('X-Inertia')) {
                return response()->json(['message' => 'Akun Anda sedang ditangguhkan oleh administrator.'], 403);
            }

            return redirect()->route('login')->withErrors([
                'username' => 'Akun Anda sedang ditangguhkan oleh administrator.',
            ]);
        }

        return $next($request);
    }
}
