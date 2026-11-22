<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\HostingAccount;
use App\Models\User;
use App\Services\ProvisionerClient;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Str;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Illuminate\Support\Facades\Log;
use Inertia\Inertia;
use Inertia\Response;

class HostingAccountController extends Controller
{
    public function index(): Response
    {
        return Inertia::render('Admin/Accounts/Index', [
            'accounts' => HostingAccount::query()
                ->with('user:id,name,email')
                ->latest()
                ->paginate(20)
                ->through(fn (HostingAccount $account) => [
                    'id' => $account->id,
                    'username' => $account->username,
                    'subdomain' => $account->subdomain,
                    'runtime' => $account->runtime,
                    'status' => $account->status,
                    'disk_quota_mb' => $account->disk_quota_mb,
                    'user' => $account->user,
                ]),
        ]);
    }

    public function create(): Response
    {
        return Inertia::render('Admin/Accounts/Create');
    }

    public function store(Request $request): RedirectResponse
    {
        $request->merge([
            'username' => strtolower((string) $request->input('username')),
            'subdomain' => strtolower((string) $request->input('subdomain')),
        ]);
        $data = $request->validate([
            'name' => ['required', 'string', 'max:120'],
            'email' => ['required', 'email', 'max:190', 'unique:users,email'],
            'username' => ['required', 'string', 'min:3', 'max:32', 'regex:/^[a-z_][a-z0-9_-]{2,31}$/', 'unique:hosting_accounts,username'],
            'subdomain' => ['required', 'string', 'min:3', 'max:50', 'regex:/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])$/', 'unique:hosting_accounts,subdomain', Rule::notIn(['www', 'panel', 'admin', 'db', 'mail'])],
            'runtime' => ['required', Rule::in(['static', 'php'])],
            'disk_quota_mb' => ['required', 'integer', 'min:100', 'max:102400'],
        ]);

        $temporaryPassword = Str::password(24);
        [$user, $account] = DB::transaction(function () use ($data, $temporaryPassword): array {
            $user = User::query()->create([
                'name' => $data['name'],
                'email' => $data['email'],
                'password' => $temporaryPassword,
                'role' => 'user',
                'password_reset_required' => true,
            ]);

            $account = $user->hostingAccounts()->create([
                'username' => strtolower($data['username']),
                'subdomain' => strtolower($data['subdomain']),
                'runtime' => $data['runtime'],
                'status' => 'pending',
                'disk_quota_mb' => $data['disk_quota_mb'],
            ]);

            return [$user, $account];
        });

        $status = "Akun #{$account->id} dibuat.";
        $credentials = ['email' => $user->email, 'password' => $temporaryPassword];

        try {
            $result = app(ProvisionerClient::class)->createAccount($account->toArray());
            $account->update([
                'status' => 'provisioned',
                'database_name' => $result['database_name'],
                'database_username' => $result['database_username'],
                'database_password' => $result['database_password'],
            ]);
            $status .= ' User Linux, database, virtual host Nginx, dan pool PHP-FPM (jika dipilih) berhasil disiapkan.';
            $credentials['database_name'] = $result['database_name'];
            $credentials['database_username'] = $result['database_username'];
            $credentials['database_password'] = $result['database_password'];
        } catch (\Throwable $exception) {
            $account->update(['status' => 'failed']);
            Log::warning('Hosting account provisioning failed.', ['account_id' => $account->id, 'exception' => $exception::class]);
            $status .= ' Provisioning gagal; periksa worker dan lakukan retry setelah masalah diperbaiki.';
        }

        // Credentials are flashed once to the authenticated admin; the account must change its panel password on first login.
        return redirect()->route('admin.accounts.index')
            ->with('status', $status)
            ->with('created_credentials', $credentials);
    }

    public function destroy(HostingAccount $account): RedirectResponse
    {
        $account->update(['status' => 'suspended']);

        return back()->with('status', 'Status akun di panel disetel suspended. Pemblokiran situs dan proses Linux belum dihubungkan.');
    }

    public function provision(HostingAccount $account): RedirectResponse
    {
        if (! in_array($account->status, ['pending', 'failed'], true)) {
            return back()->with('status', 'Akun ini tidak dapat diprovision dari status saat ini.');
        }

        try {
            $result = app(ProvisionerClient::class)->createAccount($account->toArray());
            $account->update([
                'status' => 'provisioned',
                'database_name' => $result['database_name'],
                'database_username' => $result['database_username'],
                'database_password' => $result['database_password'],
            ]);

            return back()->with('status', 'Provisioning berhasil.')->with('created_credentials', [
                'email' => $account->user->email,
                'database_name' => $result['database_name'],
                'database_username' => $result['database_username'],
                'database_password' => $result['database_password'],
            ]);
        } catch (\Throwable $exception) {
            $account->update(['status' => 'failed']);
            Log::warning('Hosting account provisioning retry failed.', ['account_id' => $account->id, 'exception' => $exception::class]);

            return back()->with('status', 'Provisioning gagal; periksa konfigurasi worker.');
        }
    }
}
