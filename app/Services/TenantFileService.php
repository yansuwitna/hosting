<?php

namespace App\Services;

use Illuminate\Http\UploadedFile;
use RuntimeException;

class TenantFileService
{
    private function root(string $username): string
    {
        if (! preg_match('/^[a-z_][a-z0-9_-]{2,31}$/', $username)) {
            throw new RuntimeException('Akun tidak valid.');
        }

        return rtrim(config('hosting.public_root', '/home'), '/').'/'.$username.'/public_html';
    }

    private function resolve(string $username, string $relative = '', bool $allowMissing = false): string
    {
        if (str_contains($relative, "\0") || str_starts_with($relative, '/')) {
            throw new RuntimeException('Path tidak valid.');
        }

        $segments = array_values(array_filter(explode('/', str_replace('\\', '/', $relative)), fn ($part) => $part !== '' && $part !== '.'));
        if (in_array('..', $segments, true)) {
            throw new RuntimeException('Path di luar document root tidak diizinkan.');
        }

        $root = $this->root($username);
        if (is_link($root)) {
            throw new RuntimeException('Document root tidak valid.');
        }

        $path = $root;
        foreach ($segments as $segment) {
            $path .= '/'.$segment;
            if (is_link($path)) {
                throw new RuntimeException('Operasi melalui symbolic link tidak diizinkan.');
            }
        }

        $realRoot = realpath($root);
        if ($realRoot === false) {
            if (! $allowMissing) {
                throw new RuntimeException('Document root belum dibuat oleh provisioning.');
            }

            return $path;
        }

        $realPath = realpath($path);
        if ($realPath === false && ! $allowMissing) {
            throw new RuntimeException('File tidak ditemukan.');
        }
        if ($realPath !== false && ! str_starts_with($realPath, $realRoot.DIRECTORY_SEPARATOR) && $realPath !== $realRoot) {
            throw new RuntimeException('Path di luar document root tidak diizinkan.');
        }

        return $realPath ?: $path;
    }

    public function list(string $username, string $path = '', string $search = '', string $sort = 'name'): array
    {
        $directory = $this->resolve($username, $path);
        if (! is_dir($directory) || ! is_readable($directory)) {
            throw new RuntimeException('Direktori tidak dapat dibaca.');
        }

        $items = [];
        foreach (scandir($directory) ?: [] as $name) {
            if ($name === '.' || $name === '..') continue;
            $fullPath = $directory.'/'.$name;
            if (is_link($fullPath)) continue;
            $items[] = [
                'name' => $name,
                'path' => trim($path.'/'.$name, '/'),
                'type' => is_dir($fullPath) ? 'folder' : 'file',
                'size' => is_file($fullPath) ? (int) filesize($fullPath) : null,
                'modifiedAt' => date(DATE_ATOM, filemtime($fullPath) ?: time()),
                'permissions' => substr(sprintf('%o', fileperms($fullPath) ?: 0), -4),
            ];
        }

        if ($search !== '') {
            $items = array_values(array_filter($items, fn ($item) => str_contains(mb_strtolower($item['name']), mb_strtolower($search))));
        }
        usort($items, function ($a, $b) use ($sort) {
            if ($sort === 'size') return ($a['size'] ?? -1) <=> ($b['size'] ?? -1);
            if ($sort === 'modified') return strcmp($a['modifiedAt'], $b['modifiedAt']);
            return [$a['type'] !== 'folder', strtolower($a['name'])] <=> [$b['type'] !== 'folder', strtolower($b['name'])];
        });

        return $items;
    }

    public function read(string $username, string $path): string
    {
        $file = $this->resolve($username, $path);
        if (! is_file($file) || ! is_readable($file) || filesize($file) > 1_000_000) {
            throw new RuntimeException('File tidak tersedia untuk diedit atau melebihi batas 1 MB.');
        }

        return (string) file_get_contents($file);
    }

    public function write(string $username, string $path, string $contents): void
    {
        if (strlen($contents) > 1_000_000) throw new RuntimeException('Batas ukuran edit file adalah 1 MB.');
        $file = $this->resolve($username, $path, true);
        $parent = dirname($file);
        if (! is_dir($parent) || ! is_writable($parent)) throw new RuntimeException('Direktori tidak dapat ditulis.');
        if (file_exists($file) && ! is_file($file)) throw new RuntimeException('Path bukan file biasa.');
        if (file_put_contents($file, $contents, LOCK_EX) === false) {
            throw new RuntimeException('File gagal disimpan.');
        }
        chmod($file, 0660);
    }

    public function upload(string $username, string $path, UploadedFile $uploadedFile, int $maxBytes = 20_971_520): void
    {
        $size = $uploadedFile->getSize();
        if ($size === false || $size > $maxBytes) {
            throw new RuntimeException('Ukuran file melebihi batas unggah 20 MB.');
        }

        $file = $this->resolve($username, $path, true);
        $parent = dirname($file);
        if (! is_dir($parent) || ! is_writable($parent)) {
            throw new RuntimeException('Direktori tujuan tidak dapat ditulis.');
        }
        if (file_exists($file) && ! is_file($file)) {
            throw new RuntimeException('Path tujuan bukan file biasa.');
        }

        $sourcePath = $uploadedFile->getRealPath();
        if ($sourcePath === false || ! is_readable($sourcePath)) {
            throw new RuntimeException('File unggahan sementara tidak dapat dibaca.');
        }

        $source = fopen($sourcePath, 'rb');
        $target = fopen($file, 'wb');
        if ($source === false || $target === false) {
            if (is_resource($source)) fclose($source);
            if (is_resource($target)) fclose($target);
            throw new RuntimeException('File unggahan gagal dibuka untuk ditulis.');
        }

        try {
            if (! flock($target, LOCK_EX)) {
                throw new RuntimeException('Gagal mengunci file tujuan.');
            }
            $copied = stream_copy_to_stream($source, $target, $maxBytes + 1);
            if ($copied === false || $copied > $maxBytes) {
                throw new RuntimeException('Ukuran file melebihi batas unggah 20 MB.');
            }
            fflush($target);
            flock($target, LOCK_UN);
        } catch (\Throwable $exception) {
            fclose($source);
            fclose($target);
            @unlink($file);
            throw $exception;
        }

        fclose($source);
        fclose($target);
        chmod($file, 0660);
    }

    public function createDirectory(string $username, string $path): void
    {
        $directory = $this->resolve($username, $path, true);
        if (! mkdir($directory, 0770) && ! is_dir($directory)) throw new RuntimeException('Folder gagal dibuat.');
    }

    public function rename(string $username, string $path, string $newName): void
    {
        if ($newName === '' || $newName === '.' || $newName === '..' || str_contains($newName, '/') || str_contains($newName, '\\')) throw new RuntimeException('Nama baru tidak valid.');
        $source = $this->resolve($username, $path);
        $parent = dirname(str_replace('\\', '/', trim($path, '/')));
        $relativeTarget = ($parent === '.' || $parent === '') ? $newName : $parent.'/'.$newName;
        $target = $this->resolve($username, $relativeTarget, true);
        if (file_exists($target)) throw new RuntimeException('Nama tujuan sudah digunakan.');
        if (! rename($source, $target)) throw new RuntimeException('Gagal mengganti nama.');
    }

    public function delete(string $username, string $path): void
    {
        $target = $this->resolve($username, $path);
        $realRoot = realpath($this->root($username));
        if ($target === $this->root($username) || ($realRoot !== false && $target === $realRoot)) {
            throw new RuntimeException('Document root tidak dapat dihapus.');
        }
        if (is_dir($target)) {
            $this->removeDirectory($target);
        } elseif (! unlink($target)) {
            throw new RuntimeException('File gagal dihapus.');
        }
    }

    public function copy(string $username, string $path, string $destination): void
    {
        $source = $this->resolve($username, $path);
        $target = $this->resolve($username, $destination, true);
        if (is_link($source) || file_exists($target)) throw new RuntimeException('Sumber atau tujuan tidak valid.');
        if (is_file($source)) {
            if (! copy($source, $target)) throw new RuntimeException('File gagal disalin.');
            return;
        }
        if (! is_dir($source)) throw new RuntimeException('Folder tidak ditemukan.');
        $this->copyDirectory($source, $target);
    }

    public function move(string $username, string $path, string $destination): void
    {
        $source = $this->resolve($username, $path);
        $target = $this->resolve($username, $destination, true);
        if (is_link($source) || file_exists($target)) throw new RuntimeException('Sumber atau tujuan tidak valid.');
        if (! rename($source, $target)) throw new RuntimeException('Gagal memindahkan item.');
    }

    public function download(string $username, string $path): string
    {
        $file = $this->resolve($username, $path);
        if (! is_file($file) || ! is_readable($file) || filesize($file) > 20_000_000) throw new RuntimeException('File tidak tersedia atau melebihi batas unduh 20 MB.');
        return $file;
    }

    private function copyDirectory(string $source, string $target): void
    {
        if (! mkdir($target, 0770)) throw new RuntimeException('Folder tujuan gagal dibuat.');
        foreach (scandir($source) ?: [] as $entry) {
            if ($entry === '.' || $entry === '..') continue;
            $from = $source.'/'.$entry;
            $to = $target.'/'.$entry;
            if (is_link($from)) throw new RuntimeException('Folder berisi symbolic link; penyalinan dibatalkan.');
            if (is_dir($from)) $this->copyDirectory($from, $to);
            else copy($from, $to);
        }
    }

    public function countFiles(string $username): ?int
    {
        try {
            $root = $this->resolve($username);
            if (! is_dir($root) || ! is_readable($root)) return null;
            $count = 0;
            $iterator = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($root, \FilesystemIterator::SKIP_DOTS));
            foreach ($iterator as $item) {
                if ($item->isLink()) continue;
                if ($item->isFile()) $count++;
            }
            return $count;
        } catch (\Throwable) {
            return null;
        }
    }

    private function removeDirectory(string $directory): void
    {
        foreach (scandir($directory) ?: [] as $entry) {
            if ($entry === '.' || $entry === '..') continue;
            $path = $directory.'/'.$entry;
            if (is_link($path)) throw new RuntimeException('Folder berisi symbolic link; penghapusan dibatalkan.');
            if (is_dir($path)) $this->removeDirectory($path);
            else unlink($path);
        }
        rmdir($directory);
    }
}
