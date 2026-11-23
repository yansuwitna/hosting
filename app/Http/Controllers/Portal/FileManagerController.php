<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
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
    public function index(Request $request, TenantFileService $files): Response
    {
        $user = $request->user('portal');
        $path = (string) $request->query('path', '');
        try {
            $items = $files->list($user->username, $path, (string) $request->query('search', ''), (string) $request->query('sort', 'name'));
            $error = null;
        } catch (Throwable $exception) {
            $items = [];
            $error = $exception->getMessage();
        }

        return Inertia::render('Portal/Files', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'currentPath' => $path,
            'items' => $items,
            'error' => $error,
        ]);
    }

    public function read(Request $request, TenantFileService $files): JsonResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024']]);
        return response()->json(['data' => $files->read($request->user('portal')->username, $data['path'])]);
    }

    public function write(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024'], 'contents' => ['present', 'nullable', 'string', 'max:1000000']]);
        $user = $request->user('portal');
        $files->write($user->username, $data['path'], (string) ($data['contents'] ?? ''));
        $this->activity($user->username, 'file_diedit', 'File '.$data['path'].' diperbarui.');
        return back()->with('status', 'File berhasil disimpan.');
    }

    public function createFile(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['nullable', 'string', 'max:1024'], 'name' => ['required', 'string', 'max:180']]);
        $path = trim(($data['path'] ?? '').'/'.$data['name'], '/');
        $user = $request->user('portal');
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

    public function upload(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['nullable', 'string', 'max:1024'], 'file' => ['required', 'file', 'max:20480']]);
        $user = $request->user('portal');
        $name = basename($data['file']->getClientOriginalName());
        $files->upload($user->username, trim(($data['path'] ?? '').'/'.$name, '/'), $data['file']);
        $this->activity($user->username, 'file_diunggah', 'File '.$name.' diunggah.');
        return back()->with('status', 'File berhasil diunggah.');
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
        return back()->with('status', 'Nama file berhasil diubah.');
    }

    public function delete(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024']]);
        $user = $request->user('portal');
        $files->delete($user->username, $data['path']);
        $this->activity($user->username, 'file_dihapus', 'Item '.$data['path'].' dihapus.');
        return back()->with('status', 'Item berhasil dihapus.');
    }

    public function transfer(Request $request, TenantFileService $files): RedirectResponse
    {
        $data = $request->validate(['path' => ['required', 'string', 'max:1024'], 'destination' => ['required', 'string', 'max:1024'], 'operation' => ['required', 'in:copy,move']]);
        $user = $request->user('portal');
        if ($data['operation'] === 'copy') $files->copy($user->username, $data['path'], $data['destination']);
        else $files->move($user->username, $data['path'], $data['destination']);
        $this->activity($user->username, 'file_'.$data['operation'], 'Item '.$data['path'].' diproses.');
        return back()->with('status', 'Operasi file berhasil.');
    }

    private function activity(string $username, string $action, string $description): void
    {
        HostingActivity::query()->create(['username' => $username, 'aktivitas' => $action, 'deskripsi' => Str::limit($description, 240)]);
    }
}
