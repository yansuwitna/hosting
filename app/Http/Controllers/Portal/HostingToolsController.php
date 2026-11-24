<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingDatabase;
use App\Models\HostingDatabaseAccount;
use App\Services\RuntimeCatalog;
use Illuminate\Support\Facades\DB;
use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class HostingToolsController extends Controller
{
    public function phpMyAdmin(Request $request): Response
    {
        $user = $request->user('portal');
        $firstDatabase = HostingDatabase::query()->where('username', $user->username)->oldest('id')->first();
        $databaseAccount = HostingDatabaseAccount::query()->where('username', $user->username)->first();

        return Inertia::render('Portal/PhpMyAdmin', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'databases' => HostingDatabase::query()->where('username', $user->username)->get(['id', 'database_name', 'created_at']),
            'url' => config('hosting.phpmyadmin_url'),
            'ssoUrl' => ($databaseAccount || $firstDatabase) ? route('portal.phpmyadmin.open') : null,
            'ssoReady' => (bool) ($databaseAccount || $firstDatabase),
        ]);
    }

    public function launchPhpMyAdmin(Request $request, int $database): \Illuminate\Http\RedirectResponse
    {
        $user = $request->user('portal');
        $record = HostingDatabase::query()->where('username', $user->username)->findOrFail($database);
        return $this->redirectToPhpMyAdmin($user->username, $record);
    }

    public function launchDefaultPhpMyAdmin(Request $request): \Illuminate\Http\RedirectResponse
    {
        $user = $request->user('portal');
        $record = HostingDatabase::query()->where('username', $user->username)->oldest('id')->first();
        $databaseAccount = HostingDatabaseAccount::query()->where('username', $user->username)->exists();
        if (! $record && ! $databaseAccount) {
            return redirect()->route('portal.phpmyadmin')->with('status', 'Buat database terlebih dahulu sebelum membuka phpMyAdmin.');
        }

        return $this->redirectToPhpMyAdmin($user->username, $record);
    }

    private function redirectToPhpMyAdmin(string $username, ?HostingDatabase $record): \Illuminate\Http\RedirectResponse
    {
        $hasAccount = HostingDatabaseAccount::query()->where('username', $username)->exists();
        if (! $hasAccount && ! $record) {
            return redirect()->route('portal.phpmyadmin')->with('status', 'Akun database belum tersedia.');
        }
        $token = bin2hex(random_bytes(32));
        DB::table('tbl_phpmyadmin_sso_tokens')
            ->where(function ($query): void {
                $query->whereNull('used_at')->where('expires_at', '<', now());
            })
            ->orWhereNotNull('used_at')
            ->delete();

        DB::table('tbl_phpmyadmin_sso_tokens')->insert([
            'token_hash' => hash('sha256', $token),
            'username' => $username,
            'database_id' => $record?->id,
            'expires_at' => now()->addSeconds(60),
            'created_at' => now(),
            'updated_at' => now(),
        ]);

        return redirect()->away(rtrim(config('hosting.phpmyadmin_url'), '/').'/hosting-signon.php?token='.$token);
    }

    public function terminal(Request $request): Response
    {
        return Inertia::render('Portal/Terminal', [
            'user' => $request->user('portal')->only('username', 'nama', 'email', 'status'),
            'terminalReady' => false,
        ]);
    }

    public function guide(Request $request, RuntimeCatalog $runtimes): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/Guide', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'domain' => config('hosting.domain', 'tkj-smkn1abang.my.id'),
            'phpMyAdminUrl' => config('hosting.phpmyadmin_url'),
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
            'availableRuntimes' => $runtimes->available(),
        ]);
    }
}
