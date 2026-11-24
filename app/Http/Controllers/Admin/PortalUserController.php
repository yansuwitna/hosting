<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\PortalUser;
use App\Models\HostingActivity;
use App\Models\HostingSettings;
use App\Models\HostingDomain;
use App\Models\HostingDatabase;
use App\Models\HostingDatabaseAccount;
use App\Services\HostingProvisioner;
use App\Services\TenantFileService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;

class PortalUserController extends Controller
{
    public function index(Request $request): Response
    {
        $validated = $request->validate([
            'search' => ['nullable', 'string', 'max:100'],
            'status' => ['nullable', Rule::in(['aktif', 'nonaktif'])],
            'sort' => ['nullable', Rule::in(['newest', 'oldest'])],
        ]);

        $query = PortalUser::query()->select(['username', 'nama', 'email', 'status', 'created_at']);

        if ($search = trim((string) ($validated['search'] ?? ''))) {
            $query->where(function ($builder) use ($search): void {
                $term = '%'.$search.'%';
                $builder->where('username', 'like', $term)
                    ->orWhere('nama', 'like', $term)
                    ->orWhere('email', 'like', $term);
            });
        }

        if (! empty($validated['status'])) {
            $query->where('status', $validated['status']);
        }

        $query->orderBy('created_at', ($validated['sort'] ?? 'newest') === 'oldest' ? 'asc' : 'desc');

        return Inertia::render('Admin/Users/Index', [
            'admin' => $request->user('admin')->only('username', 'nama', 'email'),
            'users' => $query->paginate(10)->withQueryString(),
            'filters' => [
                'search' => $validated['search'] ?? '',
                'status' => $validated['status'] ?? '',
                'sort' => $validated['sort'] ?? 'newest',
            ],
            'showCreateModal' => $request->boolean('create'),
        ]);
    }

    public function show(Request $request, string $username, TenantFileService $files): Response
    {
        $user = PortalUser::query()->whereKey($username)->firstOrFail();
        $settings = $user->hostingSettings;

        return Inertia::render('Admin/Users/Show', [
            'admin' => $request->user('admin')->only('username', 'nama', 'email'),
            'user' => $user->only('username', 'nama', 'email', 'status', 'created_at'),
            'databaseAccount' => HostingDatabaseAccount::query()->where('username', $user->username)->value('database_username'),
            'settings' => $settings?->only('disk_quota', 'disk_used', 'database_quota', 'domain_quota', 'status'),
            'fileCount' => $files->countFiles($user->username),
            'domains' => HostingDomain::query()->where('username', $user->username)->latest()->get(['id', 'subdomain', 'root_domain', 'document_root', 'status', 'ssl_status', 'created_at']),
            'databases' => HostingDatabase::query()->where('username', $user->username)->latest()->get(['id', 'database_name', 'created_at']),
            'activities' => $user->activities()->latest('created_at')->paginate(25)->withQueryString(),
        ]);
    }

    public function store(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate([
            'nama' => ['required', 'string', 'max:100'],
            'username' => ['required', 'string', 'max:32', 'regex:/^[a-z_][a-z0-9_-]{2,31}$/', 'not_in:root,www-data,nginx,http,wwwrun,apache,hosting-panel,nobody,mysql,postgres,daemon,bin,sys,sync', 'unique:tbl_pengguna,username'],
            'email' => ['required', 'string', 'email', 'max:100', 'unique:tbl_pengguna,email'],
            'password' => ['required', 'string', 'min:8', 'confirmed'],
            'status' => ['required', Rule::in(['aktif', 'nonaktif'])],
        ], [
            'username.regex' => 'Username Linux harus 3–32 karakter, diawali huruf kecil atau garis bawah, dan hanya berisi huruf kecil, angka, garis bawah, atau strip.',
            'password.confirmed' => 'Konfirmasi password tidak cocok.',
        ]);

        $databaseUsername = 'h'.substr(hash('sha256', $data['username']), 0, 10);
        $databasePassword = bin2hex(random_bytes(32));

        // The model's hashed cast stores only a bcrypt/Argon2 hash.
        DB::transaction(function () use ($data, $databaseUsername, $databasePassword): void {
                $user = PortalUser::query()->create($data);
                HostingSettings::query()->create(['username' => $user->username]);
                HostingDatabaseAccount::query()->create([
                    'username' => $user->username,
                    'database_username' => $databaseUsername,
                    'database_password' => $databasePassword,
                ]);
                HostingActivity::query()->create([
                    'username' => $user->username,
                    'aktivitas' => 'akun_dibuat',
                    'deskripsi' => 'Akun pengguna hosting dibuat oleh administrator.',
                ]);
        });

        try {
            $provisioner->request([
                'action' => 'create_user',
                'username' => $data['username'],
                'database_username' => $databaseUsername,
                'database_password' => $databasePassword,
            ]);
        } catch (\Throwable $exception) {
            report($exception);
            HostingActivity::query()->where('username', $data['username'])->delete();
            HostingDatabaseAccount::query()->where('username', $data['username'])->delete();
            HostingSettings::query()->where('username', $data['username'])->delete();
            PortalUser::query()->whereKey($data['username'])->delete();
            return back()->withErrors(['username' => 'Akun sistem operasi gagal dibuat. Data akun portal dibatalkan. '.$exception->getMessage()]);
        }

        return redirect()->route('admin.users.index')->with('status', 'Pengguna berhasil didaftarkan.');
    }

    public function update(Request $request, string $username): RedirectResponse
    {
        $user = PortalUser::query()->whereKey($username)->firstOrFail();

        $data = $request->validate([
            'nama' => ['required', 'string', 'max:100'],
            'email' => ['required', 'string', 'email', 'max:100', Rule::unique('tbl_pengguna', 'email')->ignore($user->username, 'username')],
            'password' => ['nullable', 'string', 'min:8', 'confirmed'],
            'status' => ['required', Rule::in(['aktif', 'nonaktif'])],
        ]);

        if (blank($data['password'] ?? null)) {
            unset($data['password']);
        }

        DB::transaction(function () use ($data, $user): void {
            $user->update($data);
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'akun_diperbarui',
                'deskripsi' => 'Data akun pengguna diperbarui oleh administrator.',
            ]);
        });

        return redirect()->route('admin.users.index')->with('status', 'Data pengguna berhasil diperbarui.');
    }

    public function destroy(string $username, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = PortalUser::query()->whereKey($username)->firstOrFail();

        $databases = $user->hostingDatabases()->get(['database_name', 'database_username'])
            ->map(fn ($database) => [
                'database_name' => $database->database_name,
                'database_username' => $database->database_username,
            ])->values()->all();
        $databaseAccount = HostingDatabaseAccount::query()->where('username', $user->username)->value('database_username');
        $domains = $user->domains()->get(['id', 'subdomain', 'root_domain'])
            ->map(fn ($domain) => [
                'id' => (int) $domain->id,
                'domain' => $domain->subdomain.'.'.$domain->root_domain,
            ])->values()->all();

        try {
            $provisioner->request([
                'action' => 'delete_user',
                'username' => $user->username,
                'databases' => $databases,
                'database_account' => $databaseAccount,
                'domains' => $domains,
            ]);
        } catch (\Throwable $exception) {
            report($exception);
            return back()->withErrors(['delete' => 'Penghapusan resource gagal: '.$exception->getMessage()]);
        }

        $user->delete();

        return redirect()->route('admin.users.index')->with('status', 'Akun dan seluruh resource hosting pengguna berhasil dihapus.');
    }

    public function checkAvailability(Request $request): JsonResponse
    {
        $validator = Validator::make($request->query(), [
            'username' => ['nullable', 'string', 'max:32', 'regex:/^[a-z_][a-z0-9_-]{2,31}$/'],
            'email' => ['nullable', 'string', 'email', 'max:100'],
            'except_username' => ['nullable', 'string', 'max:50', 'exists:tbl_pengguna,username'],
        ]);

        if ($validator->fails()) {
            return response()->json(['errors' => $validator->errors()], 422);
        }

        $data = $validator->validated();
        $availability = [];

        if (! empty($data['username'])) {
            $reservedUsers = ['root', 'www-data', 'nginx', 'http', 'wwwrun', 'apache', 'hosting-panel', 'nobody', 'mysql', 'postgres', 'daemon', 'bin', 'sys', 'sync'];
            $availability['username'] = ! in_array($data['username'], $reservedUsers, true)
                && ! PortalUser::query()->where('username', $data['username'])
                ->when(! empty($data['except_username']), fn ($query) => $query->where('username', '!=', $data['except_username']))
                ->exists();
        }

        if (! empty($data['email'])) {
            $availability['email'] = ! PortalUser::query()->where('email', $data['email'])
                ->when(! empty($data['except_username']), fn ($query) => $query->where('username', '!=', $data['except_username']))
                ->exists();
        }

        return response()->json(['available' => $availability]);
    }
}
