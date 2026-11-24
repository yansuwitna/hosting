<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use App\Models\HostingActivity;
use App\Models\HostingDatabase;
use App\Models\HostingDomain;
use App\Models\HostingSettings;
use App\Services\RuntimeCatalog;
use App\Services\TenantFileService;
use Inertia\Inertia;
use Inertia\Response;

class PortalDashboardController extends Controller
{
    public function __invoke(Request $request, TenantFileService $files, RuntimeCatalog $runtimes): Response
    {
        $user = $request->user('portal');
        $settings = $user->hostingSettings ?? HostingSettings::query()->firstOrCreate(['username' => $user->username]);
        $domains = HostingDomain::query()->where('username', $user->username)->latest()->get();
        $fileCount = $files->countFiles($user->username);
        $visibleDomains = $domains->take(5)->map(function (HostingDomain $domain) use ($runtimes): array {
            $data = $domain->toArray();
            $data['port_running'] = $domain->runtime === 'node' && $domain->node_port
                ? $runtimes->isLocalPortOpen((int) $domain->node_port)
                : null;

            return $data;
        })->values();

        return Inertia::render('Portal/Dashboard', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'stats' => [
                'domains' => $domains->count(),
                'databases' => HostingDatabase::query()->where('username', $user->username)->count(),
                'files' => $fileCount,
                'diskUsed' => (int) $settings->disk_used,
                'diskQuota' => (int) $settings->disk_quota,
            ],
            'settings' => $settings->only('disk_quota', 'disk_used', 'database_quota', 'domain_quota', 'status'),
            'domains' => $visibleDomains,
            'activities' => HostingActivity::query()->where('username', $user->username)->latest('created_at')->limit(6)->get(['aktivitas', 'deskripsi', 'created_at']),
        ]);
    }
}
