<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Models\HostingDomain;
use App\Services\HostingProvisioner;
use App\Services\RuntimeCatalog;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;
use Symfony\Component\HttpFoundation\StreamedResponse;
use Throwable;

class DomainManagementController extends Controller
{
    public function index(Request $request, RuntimeCatalog $runtimes): Response
    {
        $user = $request->user('portal');
        $domains = HostingDomain::query()
            ->where('username', $user->username)
            ->latest()
            ->get()
            ->map(function (HostingDomain $domain) use ($runtimes): array {
                $data = $domain->toArray();
                $data['port_running'] = $domain->runtime === 'node' && $domain->node_port
                    ? $runtimes->isLocalPortOpen((int) $domain->node_port)
                    : null;

                return $data;
            })
            ->values();

        return Inertia::render('Portal/Domains', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'domains' => $domains,
            'rootDomains' => config('hosting.root_domains', []),
            'domainQuota' => $user->hostingSettings?->domain_quota ?? 0,
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
            'availableRuntimes' => $runtimes->available(),
        ]);
    }

    public function checkAvailability(Request $request): JsonResponse
    {
        $data = $request->validate([
            'subdomain' => ['required', 'string', 'min:3', 'max:63', 'regex:/^(?!-)[a-z0-9-]+(?<!-)$/'],
            'root_domain' => ['required', 'string', Rule::in(config('hosting.root_domains', []))],
        ]);

        $username = $request->user('portal')->username;
        $taken = HostingDomain::query()->where('subdomain', $data['subdomain'])
            ->where('root_domain', $data['root_domain'])
            ->where(function ($query) use ($username): void {
                $query->where('username', '!=', $username)
                    ->orWhereNotIn('status', ['failed', 'suspended']);
            })->exists();

        return response()->json(['available' => ! $taken]);
    }

    public function store(Request $request, HostingProvisioner $provisioner, RuntimeCatalog $runtimes): RedirectResponse
    {
        $data = $request->validate([
            'subdomain' => ['required', 'string', 'min:3', 'max:63', 'regex:/^(?!-)[a-z0-9-]+(?<!-)$/'],
            'root_domain' => ['required', 'string', Rule::in(config('hosting.root_domains', []))],
            'document_root' => ['nullable', 'string', 'max:180', 'regex:/^[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$/'],
            'runtime' => ['required', Rule::in(['php', 'node', 'static'])],
            'runtime_version' => ['nullable', 'string', 'max:24'],
        ]);

        if (! $runtimes->isVersionAllowed($data['runtime'], $data['runtime_version'] ?? null)) {
            return back()->withErrors(['runtime_version' => 'Versi runtime yang dipilih tidak tersedia di server ini.']);
        }
        $runtimeVersion = $runtimes->normalizeVersion($data['runtime'], $data['runtime_version'] ?? null);

        $user = $request->user('portal');
        $settings = $user->hostingSettings()->firstOrCreate(['username' => $user->username]);

        if ($user->domains()->whereIn('status', ['pending', 'active'])->count() >= $settings->domain_quota) {
            return back()->withErrors(['subdomain' => 'Kuota domain Anda sudah penuh.']);
        }

        $relativeDocumentRoot = trim($data['document_root'] ?: $data['subdomain'], '/');
        $documentRoot = rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html/'.$relativeDocumentRoot;
        $existing = HostingDomain::query()->where('subdomain', $data['subdomain'])
            ->where('root_domain', $data['root_domain'])->first();

        if ($existing && ($existing->username !== $user->username || ! in_array($existing->status, ['failed', 'suspended'], true))) {
            return back()->withErrors(['subdomain' => 'Subdomain tersebut sudah digunakan.']);
        }

        if ($existing) {
            $existing->delete();
        }

        do {
            $domainId = random_int(1_000_000_000, 2_000_000_000);
        } while (HostingDomain::query()->whereKey($domainId)->exists());

        $provisioned = false;
        try {
            $provisionResult = $provisioner->request([
                'action' => 'create_domain',
                'username' => $user->username,
                'domain_id' => $domainId,
                'subdomain' => $data['subdomain'],
                'root_domain' => $data['root_domain'],
                'document_root' => $relativeDocumentRoot,
                'runtime' => $data['runtime'],
                'runtime_version' => $runtimeVersion,
            ]);
            $provisioned = true;

            $domain = DB::transaction(function () use ($domainId, $user, $data, $documentRoot, $runtimeVersion, $provisionResult): HostingDomain {
                $domain = new HostingDomain([
                    'username' => $user->username,
                    'subdomain' => $data['subdomain'],
                    'root_domain' => $data['root_domain'],
                    'document_root' => $documentRoot,
                    'runtime' => $data['runtime'],
                    'runtime_version' => $provisionResult['runtime_version'] ?? $runtimeVersion,
                    'node_port' => $provisionResult['node_port'] ?? null,
                    'status' => 'active',
                    'ssl_status' => 'unavailable',
                ]);
                $domain->id = $domainId;
                $domain->save();

                return $domain;
            });
        } catch (Throwable $exception) {
            if ($provisioned) {
                try {
                    $provisioner->request([
                        'action' => 'delete_domain',
                        'username' => $user->username,
                        'domain_id' => $domainId,
                        'domain' => $data['subdomain'].'.'.$data['root_domain'],
                        'runtime' => $data['runtime'],
                    ]);
                } catch (Throwable $cleanupException) {
                    report($cleanupException);
                }
            }
            report($exception);

            return back()->withErrors(['subdomain' => 'Provisioning subdomain gagal: '.$exception->getMessage()]);
        }

        try {
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'domain_dibuat',
                'deskripsi' => 'Subdomain '.$domain->subdomain.'.'.$domain->root_domain.' berhasil dibuat ('.$domain->runtime.($domain->runtime_version ? ' '.$domain->runtime_version : '').').',
            ]);
        } catch (Throwable $exception) {
            report($exception);
        }

        return redirect()->route('portal.domains')->with('status', 'Subdomain berhasil dibuat dengan runtime '.strtoupper($domain->runtime).($domain->runtime_version ? ' '.$domain->runtime_version : '').'.');
    }

    public function destroy(Request $request, int $domain, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $resource = HostingDomain::query()->where('username', $user->username)->findOrFail($domain);

        try {
            $domainName = $resource->subdomain.'.'.$resource->root_domain;
            $provisioner->request([
                'action' => 'delete_domain',
                'username' => $user->username,
                'domain_id' => $resource->id,
                'domain' => $domainName,
                'runtime' => $resource->runtime,
                'node_port' => $resource->node_port,
            ]);
            $resource->delete();
            HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'domain_dihapus', 'deskripsi' => 'Subdomain '.$domainName.' dihapus; file website dan database tetap disimpan.']);

            return back()->with('status', 'Subdomain dihapus. File website dan database tetap disimpan.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['domain' => 'Domain belum dapat dinonaktifkan: '.$exception->getMessage()]);
        }
    }

    public function update(Request $request, int $domain, HostingProvisioner $provisioner, RuntimeCatalog $runtimes): RedirectResponse
    {
        $data = $request->validate([
            'document_root' => ['required', 'string', 'max:180', 'regex:/^[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$/'],
            'runtime' => ['nullable', Rule::in(['php', 'node', 'static'])],
            'runtime_version' => ['nullable', 'string', 'max:24'],
        ]);

        $user = $request->user('portal');
        $resource = HostingDomain::query()->where('username', $user->username)->findOrFail($domain);
        $targetRuntime = $data['runtime'] ?? $resource->runtime ?? 'php';
        if (! $runtimes->isVersionAllowed($targetRuntime, $data['runtime_version'] ?? null)) {
            return back()->withErrors(['runtime_version' => 'Versi runtime yang dipilih tidak tersedia di server ini.']);
        }
        $targetVersion = $runtimes->normalizeVersion($targetRuntime, $data['runtime_version'] ?? null);

        $domainName = $resource->subdomain.'.'.$resource->root_domain;
        $publicHtmlRoot = rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html';
        $oldPrefix = $publicHtmlRoot.'/';
        if (! str_starts_with($resource->document_root, $oldPrefix)) {
            return back()->withErrors(['document_root' => 'Folder domain saat ini berada di luar public_html akun Anda.']);
        }
        $oldRelativeRoot = substr($resource->document_root, strlen($oldPrefix));
        $newDocumentRoot = $oldPrefix.$data['document_root'];

        try {
            $result = $provisioner->request([
                'action' => 'update_domain_root',
                'username' => $user->username,
                'domain_id' => $resource->id,
                'domain' => $domainName,
                'document_root' => $data['document_root'],
                'runtime' => $targetRuntime,
                'runtime_version' => $targetVersion,
                'node_port' => $resource->node_port,
            ]);

            try {
                DB::transaction(fn () => $resource->update([
                    'document_root' => $newDocumentRoot,
                    'runtime' => $targetRuntime,
                    'runtime_version' => $result['runtime_version'] ?? $targetVersion,
                    'node_port' => $result['node_port'] ?? null,
                ]));
            } catch (Throwable $exception) {
                try {
                    $provisioner->request([
                        'action' => 'update_domain_root',
                        'username' => $user->username,
                        'domain_id' => $resource->id,
                        'domain' => $domainName,
                        'document_root' => $oldRelativeRoot,
                        'runtime' => $resource->runtime ?? 'php',
                        'runtime_version' => $resource->runtime_version,
                        'node_port' => $resource->node_port,
                    ]);
                } catch (Throwable $rollbackException) {
                    report($rollbackException);
                }
                throw $exception;
            }

            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'domain_diperbarui',
                'deskripsi' => 'Konfigurasi '.$domainName.' diperbarui ('.$targetRuntime.($targetVersion ? ' '.$targetVersion : '').').',
            ]);

            return back()->with('status', 'Folder website, runtime, dan konfigurasi server berhasil diperbarui.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['document_root' => 'Konfigurasi domain gagal diperbarui: '.$exception->getMessage()]);
        }
    }

    public function restart(Request $request, int $domain, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $resource = HostingDomain::query()->where('username', $user->username)->findOrFail($domain);
        if ($resource->runtime !== 'node') {
            return back()->withErrors(['domain' => 'Restart aplikasi hanya berlaku untuk website dengan runtime Node.js.']);
        }

        try {
            $provisioner->request([
                'action' => 'restart_domain',
                'username' => $user->username,
                'domain_id' => $resource->id,
                'domain' => $resource->subdomain.'.'.$resource->root_domain,
            ]);

            return back()->with('status', 'Service Node.js untuk '.$resource->subdomain.'.'.$resource->root_domain.' berhasil di-restart.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['domain' => 'Restart Node.js gagal: '.$exception->getMessage()]);
        }
    }

    public function restartStream(Request $request, int $domain, HostingProvisioner $provisioner): StreamedResponse|JsonResponse
    {
        $user = $request->user('portal');
        $resource = HostingDomain::query()->where('username', $user->username)->findOrFail($domain);
        if ($resource->runtime !== 'node') {
            return response()->json(['ok' => false, 'message' => 'Restart aplikasi hanya berlaku untuk website dengan runtime Node.js.'], 422);
        }

        $username = $user->username;
        $domainId = (int) $resource->id;
        $domainName = $resource->subdomain.'.'.$resource->root_domain;
        $nodePort = $resource->node_port ? (int) $resource->node_port : null;

        if ($request->hasSession()) {
            $request->session()->save();
        }

        return response()->stream(function () use ($provisioner, $username, $domainId, $domainName, $nodePort): void {
            set_time_limit(45);
            ignore_user_abort(false);
            @ini_set('zlib.output_compression', '0');
            @ini_set('implicit_flush', '1');
            while (ob_get_level() > 0) {
                @ob_end_flush();
            }

            $emit = static function (array $payload): void {
                echo json_encode($payload, JSON_UNESCAPED_UNICODE)."\n";
                @flush();
            };

            try {
                $provisioner->stream([
                    'action' => 'restart_domain_stream',
                    'username' => $username,
                    'domain_id' => $domainId,
                    'domain' => $domainName,
                    'node_port' => $nodePort,
                ], function (array $event) use ($emit): void {
                    $emit($event);
                }, 40);
            } catch (Throwable $exception) {
                report($exception);
                $emit([
                    'type' => 'error',
                    'message' => $exception->getMessage(),
                ]);
            }
        }, 200, [
            'Content-Type' => 'application/x-ndjson; charset=utf-8',
            'Cache-Control' => 'no-cache, no-store, no-transform',
            'X-Accel-Buffering' => 'no',
        ]);
    }
}
