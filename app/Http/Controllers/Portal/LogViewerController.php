<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Models\HostingDomain;
use App\Services\HostingProvisioner;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class LogViewerController extends Controller
{
    public function index(Request $request): Response
    {
        $user = $request->user('portal');
        $nodeDomains = HostingDomain::query()
            ->where('username', $user->username)
            ->where('runtime', 'node')
            ->orderBy('subdomain')
            ->get(['id', 'subdomain', 'root_domain', 'node_port', 'status']);

        return Inertia::render('Portal/Logs', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'nodeDomains' => $nodeDomains,
            'initialSource' => in_array($request->query('source'), ['php', 'cron', 'node'], true)
                ? (string) $request->query('source')
                : 'php',
            'initialDomainId' => $request->integer('domain_id') ?: ($nodeDomains->first()?->id ?? null),
        ]);
    }

    public function fetch(Request $request, HostingProvisioner $provisioner): JsonResponse
    {
        $user = $request->user('portal');
        $data = $request->validate([
            'source' => ['required', Rule::in(['php', 'cron', 'node'])],
            'domain_id' => ['nullable', 'integer', 'min:1'],
            'lines' => ['nullable', 'integer', 'min:10', 'max:300'],
        ]);

        $payload = [
            'action' => 'read_logs',
            'username' => $user->username,
            'source' => $data['source'],
            'lines' => (int) ($data['lines'] ?? 100),
        ];

        if ($data['source'] === 'node') {
            $domain = HostingDomain::query()
                ->where('username', $user->username)
                ->where('runtime', 'node')
                ->find($data['domain_id'] ?? 0);

            if (! $domain) {
                return response()->json([
                    'ok' => true,
                    'source' => 'node',
                    'content' => '',
                    'file_size' => 0,
                    'lines' => $payload['lines'],
                ]);
            }

            $payload['domain_id'] = (int) $domain->id;
        }

        try {
            $result = $provisioner->request($payload);

            return response()->json([
                'ok' => true,
                'source' => $result['source'] ?? $data['source'],
                'service' => $result['service'] ?? null,
                'content' => (string) ($result['content'] ?? ''),
                'file_size' => (int) ($result['file_size'] ?? 0),
                'lines' => (int) ($result['lines'] ?? $payload['lines']),
                'fetched_at' => now()->toIso8601String(),
            ]);
        } catch (Throwable $exception) {
            return response()->json([
                'ok' => false,
                'error' => $exception->getMessage(),
            ], 422);
        }
    }

    public function clear(Request $request, HostingProvisioner $provisioner): JsonResponse
    {
        $user = $request->user('portal');
        $data = $request->validate([
            'source' => ['required', Rule::in(['php', 'cron'])],
        ]);

        try {
            $provisioner->request([
                'action' => 'clear_log',
                'username' => $user->username,
                'source' => $data['source'],
            ]);

            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'log_dibersihkan',
                'deskripsi' => 'Log '.strtoupper($data['source']).' dibersihkan oleh pengguna.',
            ]);

            return response()->json(['ok' => true, 'message' => 'Log berhasil dibersihkan.']);
        } catch (Throwable $exception) {
            return response()->json(['ok' => false, 'error' => $exception->getMessage()], 422);
        }
    }
}
