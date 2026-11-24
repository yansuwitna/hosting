<?php

use App\Http\Middleware\EnsurePortalUserIsActive;
use App\Http\Middleware\HandleInertiaRequests;
use App\Http\Middleware\RequirePasswordChange;
use Illuminate\Auth\AuthenticationException;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;
use Illuminate\Http\Request;

return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        web: __DIR__.'/../routes/web.php',
        commands: __DIR__.'/../routes/console.php',
        health: '/up',
    )
    ->withMiddleware(function (Middleware $middleware): void {
        $middleware->trustProxies(at: '*');
        $middleware->validateCsrfTokens(except: ['api/phpmyadmin/sso/consume', 'api/github/webhook/*']);
        $middleware->redirectGuestsTo(fn (Request $request): string => route('login'));
        $middleware->web(append: [HandleInertiaRequests::class]);
        $middleware->alias([
            'password.changed' => RequirePasswordChange::class,
            'portal.active' => EnsurePortalUserIsActive::class,
        ]);
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        $exceptions->render(function (AuthenticationException $exception, Request $request) {
            if ($request->isMethodSafe()) {
                return null;
            }

            return redirect()->guest(route('login'), 303);
        });
    })->create();
