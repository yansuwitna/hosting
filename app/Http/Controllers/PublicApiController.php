<?php

namespace App\Http\Controllers;

use App\Models\PortalUser;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Throwable;

class PublicApiController extends Controller
{
    public function statistics(): JsonResponse
    {
        $statistics = Cache::remember('public.statistics.v1', 60, fn (): array => [
            'totalUsers' => PortalUser::query()->count(),
            'totalSubdomains' => null,
            'activeWebsites' => null,
            'uptimePercent' => null,
            'uptimeLabel' => 'Monitoring belum terhubung',
        ]);

        return response()->json(['data' => $statistics]);
    }

    public function serverStatus(): JsonResponse
    {
        $services = Cache::remember('public.server-status.v1', 15, function (): array {
            try {
                DB::select('SELECT 1');
                $database = 'operational';
            } catch (Throwable) {
                $database = 'outage';
            }

            return [
                ['key' => 'web', 'label' => 'Web Server', 'status' => 'operational'],
                ['key' => 'dns', 'label' => 'DNS Service', 'status' => 'unknown'],
                ['key' => 'database', 'label' => 'Database', 'status' => $database],
                ['key' => 'hosting', 'label' => 'Hosting Service', 'status' => $this->provisionerStatus()],
            ];
        });

        return response()->json(['data' => $services]);
    }

    public function announcements(): JsonResponse
    {
        $announcements = Cache::remember('public.announcements.v1', 60, fn (): array => []);

        return response()->json(['data' => $announcements]);
    }

    public function recentActivities(): JsonResponse
    {
        $activities = Cache::remember('public.recent-activities.v1', 60, fn (): array => PortalUser::query()
            ->latest()
            ->limit(4)
            ->get(['created_at'])
            ->map(fn (PortalUser $user): array => [
                'title' => 'Pengguna hosting baru terdaftar',
                'publishedAt' => $user->created_at?->toIso8601String(),
            ])
            ->all());

        return response()->json(['data' => $activities]);
    }

    private function provisionerStatus(): string
    {
        $socketPath = config('hosting.provisioner_socket');
        $connection = @stream_socket_client('unix://'.$socketPath, $errorCode, $errorMessage, 1);

        if (! is_resource($connection)) {
            return 'outage';
        }

        stream_set_timeout($connection, 1);
        fwrite($connection, json_encode(['action' => 'public_health_probe'])."\n");
        $response = fgets($connection, 1024);
        fclose($connection);

        if (! is_string($response)) {
            return 'outage';
        }

        $decoded = json_decode($response, true);

        return ($decoded['error'] ?? null) === 'unsupported operation' ? 'operational' : 'partial';
    }
}
