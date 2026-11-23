<?php

namespace App\Http\Controllers;

use App\Models\GitHubRepository;
use App\Models\HostingActivity;
use App\Models\PortalUser;
use App\Services\HostingProvisioner;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Str;
use Throwable;

class GitHubWebhookController extends Controller
{
    public function handle(Request $request, string $token, HostingProvisioner $provisioner): JsonResponse
    {
        $record = GitHubRepository::query()->where('webhook_token', $token)->first();
        if (! $record || empty($record->webhook_secret)) {
            return response()->json(['ok' => false, 'message' => 'Webhook tidak ditemukan.'], 404);
        }

        $owner = PortalUser::query()->whereKey($record->username)->where('status', 'aktif')->first();
        if (! $owner) {
            return response()->json(['ok' => false, 'message' => 'Akun pemilik repository tidak aktif.'], 403);
        }

        $rawBody = $request->getContent();
        $signature = (string) $request->header('X-Hub-Signature-256', '');
        $expected = 'sha256='.hash_hmac('sha256', $rawBody, (string) $record->webhook_secret);

        if ($signature === '' || ! hash_equals($expected, $signature)) {
            $record->update([
                'last_webhook_at' => now(),
                'last_webhook_status' => 'failed',
                'last_webhook_message' => 'Signature X-Hub-Signature-256 tidak valid atau Secret belum diisi di GitHub.',
            ]);

            return response()->json([
                'ok' => false,
                'message' => 'Signature X-Hub-Signature-256 tidak valid. Pastikan Webhook Secret di GitHub sama dengan Secret di panel.',
            ], 401);
        }

        $event = strtolower((string) $request->header('X-GitHub-Event', 'push'));
        if ($event === 'ping') {
            $record->update([
                'last_webhook_at' => now(),
                'last_webhook_status' => 'ok',
                'last_webhook_message' => 'Ping berhasil diterima dari GitHub.',
            ]);

            return response()->json(['ok' => true, 'event' => 'ping', 'message' => 'Webhook terhubung.']);
        }

        if ($event !== 'push') {
            $record->update([
                'last_webhook_at' => now(),
                'last_webhook_status' => 'ignored',
                'last_webhook_message' => 'Event "'.$event.'" diabaikan (hanya memproses event push).',
            ]);

            return response()->json(['ok' => true, 'ignored' => true, 'message' => 'Event diabaikan.']);
        }

        // Support both application/json and application/x-www-form-urlencoded (payload=...)
        $payload = json_decode($rawBody, true);
        if (! is_array($payload) && is_string($request->input('payload'))) {
            $payload = json_decode((string) $request->input('payload'), true);
        }

        $ref = is_array($payload) ? (string) ($payload['ref'] ?? '') : '';
        $expectedRef = 'refs/heads/'.$record->branch;
        if ($ref !== '' && $ref !== $expectedRef) {
            $record->update([
                'last_webhook_at' => now(),
                'last_webhook_status' => 'ignored',
                'last_webhook_message' => 'Push pada '.$ref.' diabaikan (target branch: '.$record->branch.').',
            ]);

            return response()->json([
                'ok' => true,
                'ignored' => true,
                'message' => 'Branch tidak cocok (diterima '.$ref.', target '.$expectedRef.').',
            ]);
        }

        set_time_limit(190);
        try {
            $provisioner->request([
                'action' => 'github_pull',
                'username' => $record->username,
                'repository_url' => $record->repository_url,
                'branch' => $record->branch,
                'document_root' => $record->document_root,
            ]);

            $commitId = is_array($payload) ? substr((string) ($payload['after'] ?? ''), 0, 7) : '';
            $message = 'Auto-pull berhasil'.($commitId !== '' ? ' (commit '.$commitId.')' : '').'.';
            $record->update([
                'last_pulled_at' => now(),
                'last_webhook_at' => now(),
                'last_webhook_status' => 'ok',
                'last_webhook_message' => $message,
            ]);

            HostingActivity::query()->create([
                'username' => $record->username,
                'aktivitas' => 'github_webhook_pull',
                'deskripsi' => Str::limit('Webhook GitHub menarik pembaruan '.$record->repository_url.' ('.$record->branch.').', 240),
            ]);

            return response()->json([
                'ok' => true,
                'status' => 'pulled',
                'branch' => $record->branch,
                'document_root' => $record->document_root,
                'message' => $message,
            ]);
        } catch (Throwable $exception) {
            report($exception);
            $record->update([
                'last_webhook_at' => now(),
                'last_webhook_status' => 'failed',
                'last_webhook_message' => Str::limit($exception->getMessage(), 240),
            ]);

            return response()->json([
                'ok' => false,
                'message' => 'Auto-pull gagal: '.$exception->getMessage(),
            ], 500);
        }
    }
}
