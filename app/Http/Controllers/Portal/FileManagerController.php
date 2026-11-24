<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Services\DiskQuotaService;
use App\Services\TenantFileService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Str;
use Inertia\Inertia;
use Inertia\Response;
use Symfony\Component\HttpFoundation\BinaryFileResponse;
use Throwable;

class FileManagerController extends Controller
{
    public function index(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): Response
    {
        $user = $request->user('portal');
        $path = trim((string) $request->query('path', ''), '/');
        $search = (string) $request->query('search', '');
        $sort = (string) $request->query('sort', 'name');

        try {
            $items = $files->list($user->username, $path, $search, $sort);
            $error = null;
        } catch (Throwable $exception) {
            $items = [];
            $error = $exception->getMessage();
        }

        $folderCount = 0;
        $fileCount = 0;
        $totalSize = 0;
        foreach ($items as $item) {
            if ($item['type'] === 'folder') {
                $folderCount++;
            } else {
                $fileCount++;
                $totalSize += (int) ($item['size'] ?? 0);
            }
        }

        return Inertia::render('Portal/Files', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'currentPath' => $path,
            'search' => $search,
            'sort' => $sort,
            'items' => $items,
            'folderTree' => $files->folderTree($user->username),
            'stats' => [
                'folders' => $folderCount,
                'files' => $fileCount,
                'totalSize' => $totalSize,
            ],
            'diskUsage' => $diskQuota->usage($user->username, true),
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
            'error' => $error,
        ]);
    }

    public function read(Request $request, TenantFileService $files): JsonResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024']]);

        return response()->json(['data' => $files->read($request->user('portal')->username, $data['path'])]);
    }

    public function preview(Request $request, TenantFileService $files): BinaryFileResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024']]);
        $preview = $files->preview($request->user('portal')->username, $data['path']);

        return response()->file($preview['path'], [
            'Content-Type' => $preview['mime'],
            'X-Content-Type-Options' => 'nosniff',
            'Cache-Control' => 'private, max-age=60',
        ]);
    }

    public function write(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024'], 'contents' => ['present', 'nullable', 'string', 'max:1000000']]);
        $user = $request->user('portal');
        $contents = (string) ($data['contents'] ?? '');
        $existingSize = $files->pathSizeBytes($user->username, $data['path']);
        $delta = max(0, strlen($contents) - $existingSize);
        if ($delta > 0) {
            try {
                $diskQuota->assertWithinQuota($user->username, $delta);
            } catch (Throwable $exception) {
                return back()->withErrors(['file' => $exception->getMessage()]);
            }
        }
        $files->write($user->username, $data['path'], $contents);
        $diskQuota->usage($user->username, true);
        $this->activity($user->username, 'file_diedit', 'File '.$data['path'].' diperbarui.');

        return back()->with('status', 'File berhasil disimpan.');
    }

    public function createFile(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate(['path' => ['nullable', 'string', 'max:1024'], 'name' => ['required', 'string', 'max:180']]);
        $path = trim(($data['path'] ?? '').'/'.$data['name'], '/');
        $user = $request->user('portal');
        try {
            $diskQuota->assertWithinQuota($user->username, 0);
        } catch (Throwable $exception) {
            return back()->withErrors(['file' => $exception->getMessage()]);
        }
        $files->write($user->username, $path, '');
        $this->activity($user->username, 'file_dibuat', 'File '.$data['name'].' dibuat.');

        return back()->with('status', 'File berhasil dibuat.');
    }

    public function createFolder(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['nullable', 'string', 'max:1024'], 'name' => ['required', 'string', 'max:180']]);
        $user = $request->user('portal');
        $files->createDirectory($user->username, trim(($data['path'] ?? '').'/'.$data['name'], '/'));
        $this->activity($user->username, 'folder_dibuat', 'Folder '.$data['name'].' dibuat.');

        return back()->with('status', 'Folder berhasil dibuat.');
    }

    public function upload(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate([
            'path' => ['nullable', 'string', 'max:1024'],
            'file' => ['nullable', 'file', 'max:20480'],
            'files' => ['nullable', 'array', 'max:20'],
            'files.*' => ['file', 'max:20480'],
        ]);

        $uploadedList = [];
        if (! empty($data['files'])) {
            $uploadedList = $data['files'];
        } elseif (! empty($data['file'])) {
            $uploadedList = [$data['file']];
        }

        if ($uploadedList === []) {
            return back()->withErrors(['file' => 'Pilih minimal satu file untuk diunggah.']);
        }

        $user = $request->user('portal');
        $incomingBytes = 0;
        foreach ($uploadedList as $uploaded) {
            $incomingBytes += max(0, (int) ($uploaded->getSize() ?: 0));
        }
        try {
            $diskQuota->assertWithinQuota($user->username, $incomingBytes);
        } catch (Throwable $exception) {
            return back()->withErrors(['file' => $exception->getMessage()]);
        }

        $basePath = trim((string) ($data['path'] ?? ''), '/');
        $names = [];
        foreach ($uploadedList as $uploaded) {
            $name = basename($uploaded->getClientOriginalName());
            $target = $basePath === '' ? $name : $basePath.'/'.$name;
            $files->upload($user->username, $target, $uploaded);
            $names[] = $name;
        }

        $diskQuota->usage($user->username, true);
        $count = count($names);
        $this->activity($user->username, 'file_diunggah', $count === 1 ? 'File '.$names[0].' diunggah.' : $count.' file diunggah.');

        return back()->with('status', $count === 1 ? 'File berhasil diunggah.' : $count.' file berhasil diunggah.');
    }

    public function download(Request $request, TenantFileService $files): BinaryFileResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024']]);
        $file = $files->download($request->user('portal')->username, $data['path']);

        return response()->download($file, basename($file));
    }

    public function rename(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024'], 'name' => ['required', 'string', 'max:180']]);
        $files->rename($request->user('portal')->username, $data['path'], $data['name']);

        return back()->with('status', 'Nama item berhasil diubah.');
    }

    public function delete(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024']]);
        $user = $request->user('portal');
        $files->delete($user->username, $data['path']);
        $diskQuota->usage($user->username, true);
        $this->activity($user->username, 'file_dihapus', 'Item '.$data['path'].' dihapus.');

        return back()->with('status', 'Item berhasil dihapus.');
    }

    public function bulkDelete(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate([
            'paths' => ['required', 'array', 'min:1', 'max:100'],
            'paths.*' => ['required', 'string', 'max:1024'],
        ]);

        $user = $request->user('portal');
        foreach ($data['paths'] as $path) {
            $files->delete($user->username, $path);
        }
        $diskQuota->usage($user->username, true);
        $count = count($data['paths']);
        $this->activity($user->username, 'file_dihapus', $count.' item dihapus sekaligus.');

        return back()->with('status', $count.' item berhasil dihapus.');
    }

    public function compress(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate([
            'paths' => ['required', 'array', 'min:1', 'max:100'],
            'paths.*' => ['required', 'string', 'max:1024'],
            'path' => ['nullable', 'string', 'max:1024'],
            'name' => ['required', 'string', 'max:180'],
        ]);

        $user = $request->user('portal');
        $estimatedBytes = 0;
        foreach ($data['paths'] as $itemPath) {
            $estimatedBytes += $files->pathSizeBytes($user->username, $itemPath);
        }
        try {
            $diskQuota->assertWithinQuota($user->username, $estimatedBytes);
        } catch (Throwable $exception) {
            return back()->withErrors(['file' => $exception->getMessage()]);
        }

        $basePath = trim((string) ($data['path'] ?? ''), '/');
        $archiveName = basename(str_replace('\\', '/', $data['name']));
        $target = $basePath === '' ? $archiveName : $basePath.'/'.$archiveName;
        $files->compress($user->username, $data['paths'], $target);
        $diskQuota->usage($user->username, true);
        $this->activity($user->username, 'file_dikompres', 'Arsip '.$archiveName.' dibuat.');

        return back()->with('status', 'Arsip ZIP berhasil dibuat.');
    }

    public function extract(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate([
            'path' => ['required', 'string', 'max:1024'],
            'destination' => ['nullable', 'string', 'max:1024'],
        ]);

        $user = $request->user('portal');
        try {
            $uncompressed = $files->zipUncompressedBytes($user->username, $data['path']);
            $diskQuota->assertWithinQuota($user->username, $uncompressed);
        } catch (Throwable $exception) {
            return back()->withErrors(['file' => $exception->getMessage()]);
        }

        $destination = trim((string) ($data['destination'] ?? ''), '/');
        $extracted = $files->extract($user->username, $data['path'], $destination);
        $diskQuota->usage($user->username, true);
        $this->activity($user->username, 'file_diekstrak', 'Arsip '.$data['path'].' diekstrak ('.$extracted.' file).');

        return back()->with('status', 'Arsip berhasil diekstrak ('.$extracted.' file).');
    }

    public function transfer(Request $request, TenantFileService $files, DiskQuotaService $diskQuota): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024'], 'destination' => ['required', 'string', 'max:1024'], 'operation' => ['required', 'in:copy,move']]);
        $user = $request->user('portal');
        if ($data['operation'] === 'copy') {
            try {
                $copyBytes = $files->pathSizeBytes($user->username, $data['path']);
                $diskQuota->assertWithinQuota($user->username, $copyBytes);
            } catch (Throwable $exception) {
                return back()->withErrors(['file' => $exception->getMessage()]);
            }
            $files->copy($user->username, $data['path'], $data['destination']);
            $diskQuota->usage($user->username, true);
        } else {
            $files->move($user->username, $data['path'], $data['destination']);
        }
        $this->activity($user->username, 'file_'.$data['operation'], 'Item '.$data['path'].' diproses.');

        return back()->with('status', 'Operasi file berhasil.');
    }

    private function activity(string $username, string $action, string $description): void
    {
        HostingActivity::query()->create(['username' => $username, 'aktivitas' => $action, 'deskripsi' => Str::limit($description, 240)]);
    }
}
