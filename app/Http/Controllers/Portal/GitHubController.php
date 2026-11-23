<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\GitHubRepository;
use App\Models\HostingActivity;
use App\Services\HostingProvisioner;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class GitHubController extends Controller
{
    private const REPO_REGEX = '/^(?:https:\/\/github\.com\/[A-Za-z0-9-]{1,39}\/[A-Za-z0-9_.-]{1,100}(?:\.git)?\/?|git@github\.com:[A-Za-z0-9-]{1,39}\/[A-Za-z0-9_.-]{1,100}(?:\.git)?|ssh:\/\/git@github\.com\/[A-Za-z0-9-]{1,39}\/[A-Za-z0-9_.-]{1,100}(?:\.git)?)$/i';

    public function index(Request $request, HostingProvisioner $provisioner): Response
    {
        $user = $request->user('portal');

        // Ensure existing repositories have webhook token & secret
        $records = GitHubRepository::query()->where('username', $user->username)->latest()->get();
        foreach ($records as $record) {
            if (empty($record->webhook_token) || empty($record->webhook_secret)) {
                $record->update([
                    'webhook_token' => $record->webhook_token ?: bin2hex(random_bytes(20)),
                    'webhook_secret' => $record->webhook_secret ?: bin2hex(random_bytes(24)),
                ]);
            }
        }

        $sshKey = ['has_key' => false, 'public_key' => '', 'fingerprint' => ''];
        try {
            $res = $provisioner->request([
                'action' => 'github_get_ssh_key',
                'username' => $user->username,
            ]);
            $sshKey = [
                'has_key' => (bool) ($res['has_key'] ?? false),
                'public_key' => (string) ($res['public_key'] ?? ''),
                'fingerprint' => (string) ($res['fingerprint'] ?? ''),
            ];
        } catch (Throwable $exception) {
            report($exception);
        }

        $baseUrl = rtrim($request->getSchemeAndHttpHost() ?: config('app.url'), '/');

        return Inertia::render('Portal/GitHub', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'sshKey' => $sshKey,
            'repositories' => $records->map(fn (GitHubRepository $repo) => [
                'id' => $repo->id,
                'repository_url' => $repo->repository_url,
                'branch' => $repo->branch,
                'document_root' => $repo->document_root,
                'last_pulled_at' => $repo->last_pulled_at,
                'webhook_url' => $baseUrl.'/api/github/webhook/'.$repo->webhook_token,
                'webhook_secret' => (string) $repo->webhook_secret,
                'last_webhook_at' => $repo->last_webhook_at,
                'last_webhook_status' => $repo->last_webhook_status,
                'last_webhook_message' => $repo->last_webhook_message,
            ])->values()->all(),
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
        ]);
    }

    public function store(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate([
            'repository_url' => ['required', 'string', 'max:255', 'regex:'.self::REPO_REGEX],
            'branch' => ['required', 'string', 'max:100', 'regex:/^[A-Za-z0-9][A-Za-z0-9._\/-]{0,99}$/'],
            'document_root' => ['required', 'string', 'max:180', 'regex:/^[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$/'],
        ], [
            'repository_url.regex' => 'Gunakan URL GitHub HTTPS (https://github.com/owner/repo) atau SSH (git@github.com:owner/repo.git).',
        ]);

        $user = $request->user('portal');
        $repositoryUrl = $this->normalizeRepositoryUrl($data['repository_url']);

        if (GitHubRepository::query()->where('username', $user->username)->where('document_root', $data['document_root'])->exists()) {
            return back()->withErrors(['document_root' => 'Folder tersebut sudah terhubung ke repository GitHub.']);
        }

        try {
            $repository = DB::transaction(fn () => GitHubRepository::query()->create([
                'username' => $user->username,
                'repository_url' => $repositoryUrl,
                'branch' => $data['branch'],
                'document_root' => $data['document_root'],
                'webhook_token' => bin2hex(random_bytes(20)),
                'webhook_secret' => bin2hex(random_bytes(24)),
            ]));

            try {
                $provisioner->request([
                    'action' => 'github_clone',
                    'username' => $user->username,
                    'repository_url' => $repository->repository_url,
                    'branch' => $repository->branch,
                    'document_root' => $repository->document_root,
                ]);
            } catch (Throwable $exception) {
                $repository->delete();
                throw $exception;
            }

            $repository->update(['last_pulled_at' => now()]);
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'github_repository_ditambahkan',
                'deskripsi' => Str::limit('Repository '.$repository->repository_url.' di-clone ke public_html/'.$repository->document_root.'.', 240),
            ]);

            return back()->with('status', 'Repository GitHub berhasil di-clone. Webhook auto-pull siap digunakan.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['repository_url' => 'Repository gagal ditambahkan: '.$exception->getMessage()]);
        }
    }

    public function pull(Request $request, int $repository, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $record = GitHubRepository::query()->where('username', $user->username)->findOrFail($repository);

        try {
            $provisioner->request([
                'action' => 'github_pull',
                'username' => $user->username,
                'repository_url' => $record->repository_url,
                'branch' => $record->branch,
                'document_root' => $record->document_root,
            ]);
            $record->update(['last_pulled_at' => now()]);
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'github_repository_ditarik',
                'deskripsi' => Str::limit('Perubahan '.$record->repository_url.' berhasil di-pull.', 240),
            ]);

            return back()->with('status', 'Git pull berhasil. Website sudah diperbarui.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['github' => 'Git pull gagal: '.$exception->getMessage()]);
        }
    }

    public function saveSshKey(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate([
            'private_key' => ['required', 'string', 'max:16384'],
            'public_key' => ['nullable', 'string', 'max:4096'],
        ]);

        $user = $request->user('portal');
        try {
            $provisioner->request([
                'action' => 'github_save_ssh_key',
                'username' => $user->username,
                'private_key' => $data['private_key'],
                'public_key' => $data['public_key'] ?? '',
            ]);
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'ssh_key_disimpan',
                'deskripsi' => 'SSH key GitHub disimpan ke akun hosting.',
            ]);

            return back()->with('status', 'SSH Public Key & Private Key berhasil disimpan dan siap digunakan untuk clone/pull SSH.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['private_key' => 'SSH key gagal disimpan: '.$exception->getMessage()]);
        }
    }

    public function generateSshKey(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        try {
            $provisioner->request([
                'action' => 'github_generate_ssh_key',
                'username' => $user->username,
            ]);
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'ssh_key_dibuat',
                'deskripsi' => 'Pasangan SSH key Ed25519 baru dibuat untuk GitHub.',
            ]);

            return back()->with('status', 'SSH key Ed25519 baru berhasil dibuat. Salin Public Key ke GitHub (Deploy Keys / SSH Keys).');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['private_key' => 'Gagal membuat SSH key: '.$exception->getMessage()]);
        }
    }

    public function deleteSshKey(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        try {
            $provisioner->request([
                'action' => 'github_delete_ssh_key',
                'username' => $user->username,
            ]);

            return back()->with('status', 'SSH key berhasil dihapus dari akun Anda.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['private_key' => 'Gagal menghapus SSH key: '.$exception->getMessage()]);
        }
    }

    public function regenerateWebhook(Request $request, int $repository): RedirectResponse
    {
        $user = $request->user('portal');
        $record = GitHubRepository::query()->where('username', $user->username)->findOrFail($repository);
        $record->update([
            'webhook_token' => bin2hex(random_bytes(20)),
            'webhook_secret' => bin2hex(random_bytes(24)),
        ]);

        return back()->with('status', 'Webhook URL dan Secret berhasil diperbarui. Perbarui pengaturan di GitHub Anda.');
    }

    public function destroy(Request $request, int $repository): RedirectResponse
    {
        $user = $request->user('portal');
        $record = GitHubRepository::query()->where('username', $user->username)->findOrFail($repository);
        $record->delete();

        return back()->with('status', 'Koneksi repository dihapus. File website di folder tetap disimpan.');
    }

    private function normalizeRepositoryUrl(string $raw): string
    {
        $trimmed = trim($raw);
        if (preg_match('/^git@github\.com:([A-Za-z0-9-]{1,39})\/([A-Za-z0-9_.-]{1,100})(?:\.git)?$/i', $trimmed, $m)) {
            return 'git@github.com:'.$m[1].'/'.preg_replace('/\.git$/i', '', $m[2]).'.git';
        }
        if (preg_match('/^ssh:\/\/git@github\.com\/([A-Za-z0-9-]{1,39})\/([A-Za-z0-9_.-]{1,100})(?:\.git)?$/i', $trimmed, $m)) {
            return 'git@github.com:'.$m[1].'/'.preg_replace('/\.git$/i', '', $m[2]).'.git';
        }

        return rtrim(preg_replace('/\.git$/i', '', rtrim($trimmed, '/')), '/').'.git';
    }
}
