<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Models\HostingCronJob;
use App\Models\HostingDatabase;
use App\Models\HostingDatabaseAccount;
use App\Models\HostingDomain;
use App\Models\HostingSettings;
use App\Models\PortalUser;
use App\Services\DiskQuotaService;
use App\Services\HostingProvisioner;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class PortalUserController extends Controller
{
    public function index(Request $request): Response
    {
        $validated = $request->validate([
            'search' => ['nullable', 'string', 'max:100'],
            'status' => ['nullable', Rule::in(['aktif', 'nonaktif'])],
            'sort' => ['nullable', Rule::in(['newest', 'oldest'])],
        ]);

        $query = PortalUser::query()
            ->with('hostingSettings:username,disk_quota,disk_used,database_quota,domain_quota,status')
            ->select(['username', 'nama', 'email', 'status', 'created_at']);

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

    public function show(Request $request, string $username, DiskQuotaService $diskQuota): Response
    {
        $user = PortalUser::query()->whereKey($username)->firstOrFail();
        $diskUsage = $diskQuota->usage($user->username, true);
        $settings = $user->hostingSettings()->first();

        return Inertia::render('Admin/Users/Show', [
            'admin' => $request->user('admin')->only('username', 'nama', 'email'),
            'user' => $user->only('username', 'nama', 'email', 'status', 'created_at'),
            'databaseAccount' => HostingDatabaseAccount::query()->where('username', $user->username)->value('database_username'),
            'settings' => $settings?->only('disk_quota', 'disk_used', 'database_quota', 'domain_quota', 'status'),
            'diskUsage' => $diskUsage,
            'fileCount' => $diskUsage['fileCount'],
            'domains' => HostingDomain::query()->where('username', $user->username)->latest()->get(['id', 'subdomain', 'root_domain', 'document_root', 'runtime', 'runtime_version', 'node_port', 'status', 'ssl_status', 'created_at']),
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
            'disk_quota' => ['nullable', 'integer', 'min:64', 'max:102400'],
            'domain_quota' => ['nullable', 'integer', 'min:1', 'max:50'],
            'database_quota' => ['nullable', 'integer', 'min:1', 'max:50'],
        ], [
            'username.regex' => 'Username Linux harus 3–32 karakter, diawali huruf kecil atau garis bawah, dan hanya berisi huruf kecil, angka, garis bawah, atau strip.',
            'password.confirmed' => 'Konfirmasi password tidak cocok.',
        ]);

        $databaseUsername = 'h'.substr(hash('sha256', $data['username']), 0, 10);
        $databasePassword = bin2hex(random_bytes(32));

        DB::transaction(function () use ($data, $databaseUsername, $databasePassword): void {
            $user = PortalUser::query()->create([
                'username' => $data['username'],
                'nama' => $data['nama'],
                'email' => $data['email'],
                'password' => $data['password'],
                'status' => $data['status'],
            ]);
            HostingSettings::query()->create([
                'username' => $user->username,
                'disk_quota' => (int) ($data['disk_quota'] ?? 1024),
                'domain_quota' => (int) ($data['domain_quota'] ?? 5),
                'database_quota' => (int) ($data['database_quota'] ?? 5),
                'status' => $data['status'] === 'aktif' ? 'aktif' : 'suspended',
            ]);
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
        } catch (Throwable $exception) {
            report($exception);
            HostingActivity::query()->where('username', $data['username'])->delete();
            HostingDatabaseAccount::query()->where('username', $data['username'])->delete();
            HostingSettings::query()->where('username', $data['username'])->delete();
            PortalUser::query()->whereKey($data['username'])->delete();

            return back()->withErrors(['username' => 'Akun sistem operasi gagal dibuat. Data akun portal dibatalkan. '.$exception->getMessage()]);
        }

        return redirect()->route('admin.users.index')->with('status', 'Pengguna berhasil didaftarkan.');
    }

    public function update(Request $request, string $username, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = PortalUser::query()->whereKey($username)->firstOrFail();
        $previousStatus = $user->status;

        $data = $request->validate([
            'nama' => ['required', 'string', 'max:100'],
            'email' => ['required', 'string', 'email', 'max:100', Rule::unique('tbl_pengguna', 'email')->ignore($user->username, 'username')],
            'password' => ['nullable', 'string', 'min:8', 'confirmed'],
            'status' => ['required', Rule::in(['aktif', 'nonaktif'])],
            'disk_quota' => ['nullable', 'integer', 'min:64', 'max:102400'],
            'domain_quota' => ['nullable', 'integer', 'min:1', 'max:50'],
            'database_quota' => ['nullable', 'integer', 'min:1', 'max:50'],
        ]);

        if ($previousStatus !== $data['status']) {
            try {
                $this->applySystemSuspension($user, $data['status'] === 'nonaktif', $provisioner);
            } catch (Throwable $exception) {
                report($exception);

                return back()->withErrors(['status' => 'Gagal menerapkan status akun ke sistem: '.$exception->getMessage()]);
            }
        }

        $userPayload = [
            'nama' => $data['nama'],
            'email' => $data['email'],
            'status' => $data['status'],
        ];
        if (! blank($data['password'] ?? null)) {
            $userPayload['password'] = $data['password'];
        }

        DB::transaction(function () use ($userPayload, $data, $user, $previousStatus): void {
            $user->update($userPayload);
            $settings = HostingSettings::query()->firstOrCreate(['username' => $user->username]);
            $settingsUpdate = [
                'status' => $data['status'] === 'aktif' ? 'aktif' : 'suspended',
            ];
            if (array_key_exists('disk_quota', $data) && $data['disk_quota'] !== null) {
                $settingsUpdate['disk_quota'] = (int) $data['disk_quota'];
            }
            if (array_key_exists('domain_quota', $data) && $data['domain_quota'] !== null) {
                $settingsUpdate['domain_quota'] = (int) $data['domain_quota'];
            }
            if (array_key_exists('database_quota', $data) && $data['database_quota'] !== null) {
                $settingsUpdate['database_quota'] = (int) $data['database_quota'];
            }
            $settings->update($settingsUpdate);

            if ($previousStatus !== $data['status']) {
                HostingDomain::query()
                    ->where('username', $user->username)
                    ->whereIn('status', ['active', 'suspended'])
                    ->update(['status' => $data['status'] === 'aktif' ? 'active' : 'suspended']);

                HostingActivity::query()->create([
                    'username' => $user->username,
                    'aktivitas' => $data['status'] === 'aktif' ? 'akun_diaktifkan' : 'akun_ditangguhkan',
                    'deskripsi' => $data['status'] === 'aktif'
                        ? 'Akun dan layanan hosting diaktifkan kembali oleh administrator.'
                        : 'Akun dan layanan hosting ditangguhkan oleh administrator.',
                ]);
            } else {
                HostingActivity::query()->create([
                    'username' => $user->username,
                    'aktivitas' => 'akun_diperbarui',
                    'deskripsi' => 'Data akun dan kuota pengguna diperbarui oleh administrator.',
                ]);
            }
        });

        return back()->with('status', 'Data pengguna berhasil diperbarui.');
    }

    public function toggleStatus(string $username, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = PortalUser::query()->whereKey($username)->firstOrFail();
        $suspend = $user->status === 'aktif';
        $nextStatus = $suspend ? 'nonaktif' : 'aktif';

        try {
            $this->applySystemSuspension($user, $suspend, $provisioner);
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['status' => 'Gagal mengubah status layanan di sistem: '.$exception->getMessage()]);
        }

        DB::transaction(function () use ($user, $suspend, $nextStatus): void {
            $user->update(['status' => $nextStatus]);
            $settings = HostingSettings::query()->firstOrCreate(['username' => $user->username]);
            $settings->update(['status' => $suspend ? 'suspended' : 'aktif']);

            HostingDomain::query()
                ->where('username', $user->username)
                ->whereIn('status', ['active', 'suspended'])
                ->update(['status' => $suspend ? 'suspended' : 'active']);

            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => $suspend ? 'akun_ditangguhkan' : 'akun_diaktifkan',
                'deskripsi' => $suspend
                    ? 'Akun, website, Node.js, dan cron job ditangguhkan oleh administrator.'
                    : 'Akun, website, Node.js, dan cron job diaktifkan kembali oleh administrator.',
            ]);
        });

        return back()->with(
            'status',
            $suspend
                ? "Akun {$user->username} berhasil ditangguhkan (website 503, Node.js & cron dihentikan)."
                : "Akun {$user->username} berhasil diaktifkan kembali."
        );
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
        } catch (Throwable $exception) {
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

    private function applySystemSuspension(PortalUser $user, bool $suspend, HostingProvisioner $provisioner): void
    {
        $publicPrefix = rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html/';
        $domains = $user->domains()
            ->whereIn('status', ['active', 'suspended'])
            ->get()
            ->map(function (HostingDomain $domain) use ($publicPrefix): array {
                $docRoot = (string) $domain->document_root;
                if (str_starts_with($docRoot, $publicPrefix)) {
                    $docRoot = substr($docRoot, strlen($publicPrefix));
                }
                $docRoot = trim($docRoot, '/') ?: $domain->subdomain;

                return [
                    'id' => (int) $domain->id,
                    'domain' => $domain->subdomain.'.'.$domain->root_domain,
                    'document_root' => $docRoot,
                    'runtime' => $domain->runtime ?: 'php',
                    'runtime_version' => $domain->runtime_version,
                    'node_port' => $domain->node_port ? (int) $domain->node_port : null,
                ];
            })
            ->values()
            ->all();

        if ($suspend) {
            $provisioner->request([
                'action' => 'suspend_user',
                'username' => $user->username,
                'domains' => $domains,
            ]);

            return;
        }

        $cronJobs = HostingCronJob::query()
            ->where('username', $user->username)
            ->where('is_active', true)
            ->orderBy('id')
            ->get(['id', 'name', 'schedule', 'working_dir', 'command'])
            ->map(fn (HostingCronJob $job) => [
                'id' => (int) $job->id,
                'name' => $job->name,
                'schedule' => $job->schedule,
                'working_dir' => $job->working_dir,
                'command' => $job->command,
            ])
            ->values()
            ->all();

        $provisioner->request([
            'action' => 'unsuspend_user',
            'username' => $user->username,
            'domains' => $domains,
            'cron_jobs' => $cronJobs,
        ]);
    }
}
