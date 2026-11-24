<?php

namespace App\Http\Controllers;

use App\Models\HostingActivity;
use App\Models\HostingDatabase;
use App\Models\HostingDomain;
use App\Models\HostingSettings;
use App\Services\DiskQuotaService;
use App\Services\RuntimeCatalog;
use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class PortalDashboardController extends Controller
{
    public function __invoke(Request $request, DiskQuotaService $diskQuota, RuntimeCatalog $runtimes): Response
    {
        $user = $request->user('portal');
        $diskUsage = $diskQuota->usage($user->username, true);
        $settings = $user->hostingSettings()->first() ?? HostingSettings::query()->firstOrCreate(['username' => $user->username]);
        $domains = HostingDomain::query()->where('username', $user->username)->latest()->get();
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
                'files' => $diskUsage['fileCount'],
                'diskUsed' => $diskUsage['usedMb'],
                'diskQuota' => $diskUsage['quotaMb'],
            ],
            'diskUsage' => $diskUsage,
            'settings' => $settings->only('disk_quota', 'disk_used', 'database_quota', 'domain_quota', 'status'),
            'domains' => $visibleDomains,
            'activities' => HostingActivity::query()->where('username', $user->username)->latest('created_at')->limit(6)->get(['aktivitas', 'deskripsi', 'created_at']),
        ]);
    }
}
