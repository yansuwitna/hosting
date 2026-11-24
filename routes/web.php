<?php

use App\Http\Controllers\Admin\AdminDashboardController;
use App\Http\Controllers\Admin\AdminSessionController;
use App\Http\Controllers\Admin\PortalUserController;
use App\Http\Controllers\Admin\SiteAppearanceController;
use App\Http\Controllers\Auth\PortalSessionController;
use App\Http\Controllers\GitHubWebhookController;
use App\Http\Controllers\HomeController;
use App\Http\Controllers\PortalDashboardController;
use App\Http\Controllers\Portal\CronJobController;
use App\Http\Controllers\Portal\DatabaseManagementController;
use App\Http\Controllers\Portal\DomainManagementController;
use App\Http\Controllers\Portal\FileManagerController;
use App\Http\Controllers\Portal\GitHubController;
use App\Http\Controllers\Portal\HostingToolsController;
use App\Http\Controllers\Portal\LogViewerController;
use App\Http\Controllers\Portal\ProfileController;
use App\Http\Controllers\Portal\TerminalController;
use App\Http\Controllers\PublicApiController;
use App\Http\Controllers\PhpMyAdminSsoController;
use Illuminate\Support\Facades\Route;
use Inertia\Inertia;

Route::get('/', HomeController::class)->name('home');

Route::prefix('api/public')->name('api.public.')->group(function () {
    Route::get('/statistics', [PublicApiController::class, 'statistics'])->name('statistics');
    Route::get('/server-status', [PublicApiController::class, 'serverStatus'])->name('server-status');
    Route::get('/announcements', [PublicApiController::class, 'announcements'])->name('announcements');
    Route::get('/recent-activities', [PublicApiController::class, 'recentActivities'])->name('recent-activities');
});

Route::get('/login', [PortalSessionController::class, 'create'])->name('login');
Route::post('/login', [PortalSessionController::class, 'store'])->middleware('throttle:portal-login')->name('login.store');
Route::post('/api/phpmyadmin/sso/consume', [PhpMyAdminSsoController::class, 'consume'])->middleware('throttle:30,1')->name('phpmyadmin.sso.consume');
Route::post('/api/github/webhook/{token}', [GitHubWebhookController::class, 'handle'])->where('token', '[a-f0-9]{40}')->middleware('throttle:30,1')->name('github.webhook');

Route::get('/forgot-password', fn () => Inertia::render('Auth/ForgotPassword'))->name('password.request');

Route::middleware('auth:admin')->prefix('admin')->name('admin.')->group(function () {
    Route::post('/logout', [AdminSessionController::class, 'destroy'])->name('logout');
    Route::get('/', AdminDashboardController::class)->name('dashboard');
    Route::get('/users', [PortalUserController::class, 'index'])->name('users.index');
    Route::post('/users', [PortalUserController::class, 'store'])->name('users.store');
    Route::get('/users/check-availability', [PortalUserController::class, 'checkAvailability'])->name('users.check-availability');
    Route::get('/users/{username}', [PortalUserController::class, 'show'])->where('username', '[A-Za-z0-9_.-]+')->name('users.show');
    Route::put('/users/{username}', [PortalUserController::class, 'update'])->where('username', '[A-Za-z0-9_.-]+')->name('users.update');
    Route::post('/users/{username}/toggle-status', [PortalUserController::class, 'toggleStatus'])->where('username', '[A-Za-z0-9_.-]+')->name('users.toggle-status');
    Route::delete('/users/{username}', [PortalUserController::class, 'destroy'])->where('username', '[A-Za-z0-9_.-]+')->name('users.destroy');
    Route::get('/appearance', [SiteAppearanceController::class, 'edit'])->name('appearance.edit');
    Route::post('/appearance', [SiteAppearanceController::class, 'update'])->name('appearance.update');
});

Route::middleware(['auth:portal', 'portal.active'])->group(function () {
    Route::post('/logout', [PortalSessionController::class, 'destroy'])->name('portal.logout');
    Route::get('/akun', PortalDashboardController::class)->name('portal.dashboard');
    Route::prefix('akun')->name('portal.')->group(function () {
        Route::get('/domains/check-availability', [DomainManagementController::class, 'checkAvailability'])->name('domains.check');
        Route::get('/domains', [DomainManagementController::class, 'index'])->name('domains');
        Route::post('/domains', [DomainManagementController::class, 'store'])->name('domains.store');
        Route::put('/domains/{domain}', [DomainManagementController::class, 'update'])->whereNumber('domain')->name('domains.update');
        Route::post('/domains/{domain}/restart', [DomainManagementController::class, 'restart'])->whereNumber('domain')->name('domains.restart');
        Route::post('/domains/{domain}/restart-stream', [DomainManagementController::class, 'restartStream'])->whereNumber('domain')->name('domains.restart-stream');
        Route::delete('/domains/{domain}', [DomainManagementController::class, 'destroy'])->whereNumber('domain')->name('domains.destroy');
        Route::get('/databases', [DatabaseManagementController::class, 'index'])->name('databases');
        Route::post('/databases', [DatabaseManagementController::class, 'store'])->name('databases.store');
        Route::delete('/databases/{database}', [DatabaseManagementController::class, 'destroy'])->whereNumber('database')->name('databases.destroy');
        Route::put('/databases/{database}/password', [DatabaseManagementController::class, 'changePassword'])->whereNumber('database')->name('databases.password');
        Route::get('/phpmyadmin', [HostingToolsController::class, 'phpMyAdmin'])->name('phpmyadmin');
        Route::get('/phpmyadmin/open', [HostingToolsController::class, 'launchDefaultPhpMyAdmin'])->name('phpmyadmin.open');
        Route::get('/phpmyadmin/sso/{database}', [HostingToolsController::class, 'launchPhpMyAdmin'])->whereNumber('database')->name('phpmyadmin.sso');
        Route::get('/files', [FileManagerController::class, 'index'])->name('files');
        Route::get('/files/read', [FileManagerController::class, 'read'])->name('files.read');
        Route::get('/files/preview', [FileManagerController::class, 'preview'])->name('files.preview');
        Route::put('/files/write', [FileManagerController::class, 'write'])->name('files.write');
        Route::post('/files/create-file', [FileManagerController::class, 'createFile'])->name('files.create-file');
        Route::post('/files/create-folder', [FileManagerController::class, 'createFolder'])->name('files.create-folder');
        Route::post('/files/upload', [FileManagerController::class, 'upload'])->name('files.upload');
        Route::get('/files/download', [FileManagerController::class, 'download'])->name('files.download');
        Route::post('/files/rename', [FileManagerController::class, 'rename'])->name('files.rename');
        Route::post('/files/compress', [FileManagerController::class, 'compress'])->name('files.compress');
        Route::post('/files/extract', [FileManagerController::class, 'extract'])->name('files.extract');
        Route::delete('/files/bulk', [FileManagerController::class, 'bulkDelete'])->name('files.bulk-delete');
        Route::delete('/files', [FileManagerController::class, 'delete'])->name('files.delete');
        Route::post('/files/transfer', [FileManagerController::class, 'transfer'])->name('files.transfer');
        Route::get('/terminal', [TerminalController::class, 'index'])->name('terminal');
        Route::post('/terminal/exec', [TerminalController::class, 'exec'])->middleware('throttle:30,1')->name('terminal.exec');
        Route::post('/terminal/stream', [TerminalController::class, 'stream'])->middleware('throttle:30,1')->name('terminal.stream');
        Route::get('/cronjobs', [CronJobController::class, 'index'])->name('cronjobs');
        Route::post('/cronjobs', [CronJobController::class, 'store'])->name('cronjobs.store');
        Route::put('/cronjobs/{cronJob}', [CronJobController::class, 'update'])->whereNumber('cronJob')->name('cronjobs.update');
        Route::post('/cronjobs/{cronJob}/run', [CronJobController::class, 'runNow'])->whereNumber('cronJob')->middleware('throttle:15,1')->name('cronjobs.run');
        Route::delete('/cronjobs/{cronJob}', [CronJobController::class, 'destroy'])->whereNumber('cronJob')->name('cronjobs.destroy');
        Route::get('/logs', [LogViewerController::class, 'index'])->name('logs');
        Route::get('/logs/fetch', [LogViewerController::class, 'fetch'])->middleware('throttle:60,1')->name('logs.fetch');
        Route::post('/logs/clear', [LogViewerController::class, 'clear'])->middleware('throttle:20,1')->name('logs.clear');
        Route::get('/panduan', [HostingToolsController::class, 'guide'])->name('guide');
        Route::get('/github', [GitHubController::class, 'index'])->name('github');
        Route::post('/github', [GitHubController::class, 'store'])->name('github.store');
        Route::post('/github/ssh-key', [GitHubController::class, 'saveSshKey'])->name('github.ssh-key.save');
        Route::post('/github/ssh-key/generate', [GitHubController::class, 'generateSshKey'])->name('github.ssh-key.generate');
        Route::delete('/github/ssh-key', [GitHubController::class, 'deleteSshKey'])->name('github.ssh-key.delete');
        Route::post('/github/{repository}/pull', [GitHubController::class, 'pull'])->whereNumber('repository')->name('github.pull');
        Route::post('/github/{repository}/webhook/regenerate', [GitHubController::class, 'regenerateWebhook'])->whereNumber('repository')->name('github.webhook.regenerate');
        Route::delete('/github/{repository}', [GitHubController::class, 'destroy'])->whereNumber('repository')->name('github.destroy');
        Route::get('/profile', [ProfileController::class, 'show'])->name('profile');
        Route::put('/profile', [ProfileController::class, 'update'])->name('profile.update');
        Route::put('/profile/password', [ProfileController::class, 'changePassword'])->name('profile.password');
    });
});
