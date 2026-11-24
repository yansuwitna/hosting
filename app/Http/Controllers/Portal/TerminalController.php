<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Services\HostingProvisioner;
use App\Services\TenantFileService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Str;
use Inertia\Inertia;
use Inertia\Response;
use Symfony\Component\HttpFoundation\StreamedResponse;
use Throwable;

class TerminalController extends Controller
{
    public function index(Request $request, TenantFileService $files): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/Terminal', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'terminalReady' => true,
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
            'folders' => $this->flattenFolders($files->folderTree($user->username, 2, 100)),
            'quickCommands' => [
                ['label' => 'composer install', 'command' => 'composer install --no-interaction --optimize-autoloader'],
                ['label' => 'composer update', 'command' => 'composer update --no-interaction'],
                ['label' => 'npm install', 'command' => 'npm install'],
                ['label' => 'npm run build', 'command' => 'npm run build'],
                ['label' => 'php artisan migrate', 'command' => 'php artisan migrate --force'],
                ['label' => 'artisan optimize:clear', 'command' => 'php artisan optimize:clear'],
                ['label' => 'git status', 'command' => 'git status'],
                ['label' => 'Cek versi runtime', 'command' => 'php -v | head -n 1 && composer --version && node -v && npm -v'],
            ],
        ]);
    }

    public function exec(Request $request, HostingProvisioner $provisioner): JsonResponse
    {
        set_time_limit(190);
        $data = $request->validate([
            'command' => ['required', 'string', 'max:1000'],
            'cwd' => ['nullable', 'string', 'max:240'],
        ]);

        $command = trim($data['command']);
        if ($command === '' || str_contains($command, "\0")) {
            return response()->json(['ok' => false, 'message' => 'Perintah tidak valid.'], 422);
        }

        $user = $request->user('portal');
        $cwd = trim((string) ($data['cwd'] ?? ''), '/');

        try {
            $result = $provisioner->request([
                'action' => 'terminal_exec',
                'username' => $user->username,
                'cwd' => $cwd,
                'command' => $command,
                'timeout' => 180,
            ]);

            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'terminal_command',
                'deskripsi' => Str::limit('Terminal: '.$command, 240),
            ]);

            return response()->json([
                'ok' => true,
                'output' => (string) ($result['output'] ?? ''),
                'exit_code' => (int) ($result['exit_code'] ?? 0),
                'cwd' => (string) ($result['cwd'] ?? $cwd),
                'duration_ms' => (int) ($result['duration_ms'] ?? 0),
            ]);
        } catch (Throwable $exception) {
            report($exception);

            return response()->json([
                'ok' => false,
                'message' => $exception->getMessage(),
            ], 422);
        }
    }

    public function stream(Request $request, HostingProvisioner $provisioner): StreamedResponse|JsonResponse
    {
        $data = $request->validate([
            'command' => ['required', 'string', 'max:1000'],
            'cwd' => ['nullable', 'string', 'max:240'],
        ]);

        $command = trim($data['command']);
        if ($command === '' || str_contains($command, "\0")) {
            return response()->json(['ok' => false, 'message' => 'Perintah tidak valid.'], 422);
        }

        $user = $request->user('portal');
        $username = $user->username;
        $cwd = trim((string) ($data['cwd'] ?? ''), '/');

        // Release session lock early so other tabs/requests aren't blocked during long builds
        if ($request->hasSession()) {
            $request->session()->save();
        }

        HostingActivity::query()->create([
            'username' => $username,
            'aktivitas' => 'terminal_command',
            'deskripsi' => Str::limit('Terminal: '.$command, 240),
        ]);

        return response()->stream(function () use ($provisioner, $username, $cwd, $command): void {
            set_time_limit(195);
            ignore_user_abort(false);
            if (function_exists('apache_setenv')) {
                @apache_setenv('no-gzip', '1');
            }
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
                    'action' => 'terminal_stream',
                    'username' => $username,
                    'cwd' => $cwd,
                    'command' => $command,
                    'timeout' => 180,
                ], function (array $event) use ($emit): void {
                    $emit($event);
                });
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

    private function flattenFolders(array $nodes): array
    {
        $result = [];
        foreach ($nodes as $node) {
            $result[] = $node['path'];
            if (! empty($node['children'])) {
                $result = array_merge($result, $this->flattenFolders($node['children']));
            }
        }

        return $result;
    }
}
