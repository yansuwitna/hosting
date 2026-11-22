<?php

use App\Http\Controllers\Admin\HostingAccountController;
use App\Http\Controllers\Auth\SessionController;
use App\Http\Controllers\Auth\PasswordChangeController;
use App\Http\Controllers\DashboardController;
use App\Http\Controllers\SiteController;
use Illuminate\Support\Facades\Route;

Route::middleware('guest')->group(function () {
    Route::get('/login', [SessionController::class, 'create'])->name('login');
    Route::post('/login', [SessionController::class, 'store'])->middleware('throttle:login');
});

Route::middleware('auth')->group(function () {
    Route::post('/logout', [SessionController::class, 'destroy'])->name('logout');
    Route::get('/password/change', [PasswordChangeController::class, 'create'])->name('password.change');
    Route::put('/password/change', [PasswordChangeController::class, 'update'])->name('password.update');

    Route::middleware('password.changed')->group(function () {
        Route::get('/', DashboardController::class)->name('dashboard');
        Route::get('/site', SiteController::class)->name('site');

        Route::middleware('can:manage-hosting')->prefix('admin')->name('admin.')->group(function () {
            Route::resource('accounts', HostingAccountController::class)->except(['show', 'edit', 'update']);
            Route::post('accounts/{account}/provision', [HostingAccountController::class, 'provision'])->name('accounts.provision');
        });
    });
});
