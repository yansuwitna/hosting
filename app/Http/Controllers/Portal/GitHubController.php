<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\GitHubRepository;
use App\Models\HostingActivity;
use App\Services\HostingProvisioner;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class GitHubController extends Controller
{
    public function index(Request $request): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/GitHub', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'repositories' => GitHubRepository::query()->where('username', $user->username)->latest()->get(),
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
        ]);
    }

    public function store(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $data = $request->validate([
            'repository_url' => ['required', 'string', 'max:255', 'regex:/^https:\/\/github\.com\/[A-Za-z0-9-]{1,39}\/[A-Za-z0-9_.-]{1,100}(?:\.git)?\/?$/i'],
            'branch' => ['required', 'string', 'max:100', 'regex:/^[A-Za-z0-9][A-Za-z0-9._\/-]{0,99}$/'],
            'document_root' => ['required', 'string', 'max:180', 'regex:/^[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$/'],
        ]);
        $user = $request->user('portal');
        $repositoryUrl = rtrim(preg_replace('/\.git$/i', '', rtrim($data['repository_url'], '/')), '/').'.git';

        if (GitHubRepository::query()->where('username', $user->username)->where('document_root', $data['document_root'])->exists()) {
            return back()->withErrors(['document_root' => 'Folder tersebut sudah terhubung ke repository GitHub.']);
        }

        try {
            $repository = DB::transaction(fn () => GitHubRepository::query()->create([
                'username' => $user->username,
                'repository_url' => $repositoryUrl,
                'branch' => $data['branch'],
                'document_root' => $data['document_root'],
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
                'deskripsi' => 'Repository '.$repository->repository_url.' di-clone ke public_html/'.$repository->document_root.'.',
            ]);

            return back()->with('status', 'Repository GitHub berhasil di-clone ke folder website.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['repository_url' => 'Repository gagal ditambahkan. Pastikan URL GitHub publik, branch tersedia, dan folder belum digunakan.']);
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
                'deskripsi' => 'Perubahan '.$record->repository_url.' berhasil di-pull.',
            ]);

            return back()->with('status', 'Git pull berhasil. Website sudah diperbarui.');
        } catch (Throwable $exception) {
            report($exception);

            return back()->withErrors(['github' => 'Git pull gagal. Pastikan repository masih tersedia dan folder tidak memiliki perubahan Git lokal yang konflik.']);
        }
    }

    public function destroy(Request $request, int $repository): RedirectResponse
    {
        $user = $request->user('portal');
        $record = GitHubRepository::query()->where('username', $user->username)->findOrFail($repository);
        $record->delete();

        return back()->with('status', 'Koneksi repository dihapus. File website di folder tetap disimpan.');
    }
}
