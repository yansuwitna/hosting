<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Models\HostingDomain;
use App\Models\HostingSettings;
use App\Services\HostingProvisioner;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class DomainManagementController extends Controller
{
    public function index(Request $request): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/Domains', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'domains' => HostingDomain::query()->where('username', $user->username)->latest()->get(),
            'rootDomains' => config('hosting.root_domains', []),
            'domainQuota' => $user->hostingSettings?->domain_quota ?? 0,
        ]);
    }

    public function checkAvailability(Request $request): JsonResponse
    {
        $data = $request->validate([
            'subdomain' => ['required', 'string', 'min:3', 'max:63', 'regex:/^(?!-)[a-z0-9-]+(?<!-)$/'],
            'root_domain' => ['required', 'string', Rule::in(config('hosting.root_domains', []))],
        ]);

        $taken = HostingDomain::query()->where('subdomain', $data['subdomain'])
            ->where('root_domain', $data['root_domain'])->exists();

        return response()->json(['available' => ! $taken]);
    }

    public function store(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate([
            'subdomain' => ['required', 'string', 'min:3', 'max:63', 'regex:/^(?!-)[a-z0-9-]+(?<!-)$/'],
            'root_domain' => ['required', 'string', Rule::in(config('hosting.root_domains', []))],
            'runtime' => ['required', Rule::in(['php', 'static'])],
        ]);
        $user = $request->user('portal');
        $settings = $user->hostingSettings()->firstOrCreate(['username' => $user->username]);

        if ($user->domains()->whereIn('status', ['pending', 'active'])->count() >= $settings->domain_quota) {
            return back()->withErrors(['subdomain' => 'Kuota domain Anda sudah penuh.']);
        }

        $domain = DB::transaction(fn () => HostingDomain::query()->create([
            'username' => $user->username,
            'subdomain' => $data['subdomain'],
            'root_domain' => $data['root_domain'],
            'document_root' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html/'.$data['subdomain'],
            'status' => 'pending',
            'ssl_status' => 'unavailable',
        ]));

        try {
            $provisioner->request([
                'action' => 'create_domain',
                'username' => $user->username,
                'domain_id' => $domain->id,
                'subdomain' => $domain->subdomain,
                'root_domain' => $domain->root_domain,
                'runtime' => $data['runtime'],
            ]);
            $domain->update(['status' => 'active']);
            HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'domain_dibuat', 'deskripsi' => 'Subdomain '.$domain->subdomain.'.'.$domain->root_domain.' berhasil dibuat.']);

            return redirect()->route('portal.domains')->with('status', 'Subdomain berhasil dibuat. SSL dan DNS dikelola sesuai dukungan infrastruktur.');
        } catch (Throwable $exception) {
            $domain->update(['status' => 'failed']);
            report($exception);

            return back()->withErrors(['subdomain' => 'Provisioning subdomain gagal. Periksa status worker sebelum mencoba kembali.']);
        }
    }

    public function destroy(Request $request, int $domain, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $resource = HostingDomain::query()->where('username', $user->username)->findOrFail($domain);

        try {
            $provisioner->request(['action' => 'delete_domain', 'username' => $user->username, 'domain_id' => $resource->id]);
            $resource->update(['status' => 'suspended']);
            HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'domain_dinonaktifkan', 'deskripsi' => 'Konfigurasi web untuk domain '.$resource->subdomain.' dinonaktifkan.']);

            return back()->with('status', 'Domain dinonaktifkan. File website tetap disimpan.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['domain' => 'Domain belum dapat dinonaktifkan karena worker provisioning tidak tersedia.']);
        }
    }
}
