<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Models\HostingDatabase;
use App\Models\HostingDatabaseAccount;
use App\Services\HostingProvisioner;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class DatabaseManagementController extends Controller
{
    public function index(Request $request): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/Databases', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'databases' => HostingDatabase::query()->where('username', $user->username)->latest()->get(['id', 'username', 'database_name', 'created_at']),
            'databaseQuota' => $user->hostingSettings?->database_quota ?? 0,
            'databasePrefix' => strtolower($user->username).'_',
            'databaseNameLimit' => max(0, 32 - strlen(strtolower($user->username).'_')),
            'pmaUrl' => config('hosting.phpmyadmin_url'),
        ]);
    }

    public function store(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate([
            'database_name' => ['required', 'string', 'min:3', 'max:32', 'regex:/^[a-zA-Z][a-zA-Z0-9_]*$/'],
            'password' => ['required', 'string', 'min:12', 'confirmed'],
        ]);
        $user = $request->user('portal');
        $settings = $user->hostingSettings()->firstOrCreate(['username' => $user->username]);

        if ($user->hostingDatabases()->count() >= $settings->database_quota) {
            return back()->withErrors(['database_name' => 'Kuota database Anda sudah penuh.']);
        }

        $prefix = strtolower($user->username).'_';
        $maxSlugLength = 32 - strlen($prefix);
        if ($maxSlugLength < 3) {
            return back()->withErrors(['database_name' => 'Username terlalu panjang untuk membuat nama database maksimal 32 karakter.']);
        }
        $slug = strtolower(substr($data['database_name'], 0, $maxSlugLength));
        $databaseName = $prefix.$slug;
        $databaseUser = $databaseName;

        if (HostingDatabase::query()->where('database_name', $databaseName)->exists()) {
            return back()->withErrors(['database_name' => 'Nama database sudah digunakan. Pilih nama lain.']);
        }

        $record = DB::transaction(fn () => HostingDatabase::query()->create([
            'username' => $user->username,
            'database_name' => $databaseName,
            'database_username' => $databaseUser,
            'database_password' => $data['password'],
        ]));

        try {
            $provisioner->request([
                'action' => 'create_database',
                'username' => $user->username,
                'database_name' => $record->database_name,
                'database_username' => $record->database_username,
                'database_password' => $data['password'],
                'phpmyadmin_username' => HostingDatabaseAccount::query()->where('username', $user->username)->value('database_username'),
            ]);
            HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'database_dibuat', 'deskripsi' => 'Database '.$record->database_name.' berhasil dibuat.']);

            return back()->with('status', 'Database berhasil dibuat. Kata sandi tidak akan ditampilkan kembali.');
        } catch (Throwable $exception) {
            report($exception);
            $record->delete();

            return back()->withErrors(['database_name' => 'Database belum dapat dibuat. Periksa worker provisioning dan coba lagi.']);
        }
    }

    public function destroy(Request $request, int $database, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $record = HostingDatabase::query()->where('username', $user->username)->find($database);
        if (! $record) {
            return back()->with('status', 'Database tersebut sudah tidak tercatat pada akun ini. Daftar telah diperbarui.');
        }

        try {
            $provisioner->request([
                'action' => 'delete_database',
                'username' => $user->username,
                'database_name' => $record->database_name,
                'database_username' => $record->database_username,
                'phpmyadmin_username' => HostingDatabaseAccount::query()->where('username', $user->username)->value('database_username'),
            ]);
            $record->delete();
            HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'database_dihapus', 'deskripsi' => 'Database '.$record->database_name.' dihapus.']);

            return back()->with('status', 'Database dan user database berhasil dihapus.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['database' => 'Database gagal dihapus.']);
        }
    }

    public function changePassword(Request $request, int $database, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate(['password' => ['required', 'string', 'min:12', 'confirmed']]);
        $user = $request->user('portal');
        $record = HostingDatabase::query()->where('username', $user->username)->findOrFail($database);

        try {
            $provisioner->request(['action' => 'change_database_password', 'username' => $user->username, 'database_name' => $record->database_name, 'database_username' => $record->database_username, 'database_password' => $data['password']]);
            $record->update(['database_password' => $data['password']]);
            HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'password_database_diubah', 'deskripsi' => 'Password database '.$record->database_name.' diperbarui.']);

            return back()->with('status', 'Password database berhasil diganti.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['database' => 'Password database gagal diganti.']);
        }
    }
}
