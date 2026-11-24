<?php

namespace App\Services;

use Illuminate\Http\UploadedFile;
use RuntimeException;
use ZipArchive;

class TenantFileService
{
    private const IMAGE_EXTENSIONS = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp'];

    private const EDITABLE_EXTENSIONS = [
        'txt', 'html', 'htm', 'css', 'scss', 'js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx',
        'json', 'php', 'phtml', 'py', 'sh', 'md', 'sql', 'xml', 'yml', 'yaml', 'ini',
        'conf', 'env', 'htaccess', 'vue', 'svg', 'csv', 'log', 'gitignore', 'lock',
    ];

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
            if ($name === '.' || $name === '..') {
                continue;
            }
            $fullPath = $directory.'/'.$name;
            if (is_link($fullPath)) {
                continue;
            }
            $isDir = is_dir($fullPath);
            $extension = $isDir ? '' : strtolower(pathinfo($name, PATHINFO_EXTENSION));
            $items[] = [
                'name' => $name,
                'path' => trim($path.'/'.$name, '/'),
                'type' => $isDir ? 'folder' : 'file',
                'extension' => $extension,
                'isHidden' => str_starts_with($name, '.'),
                'isImage' => ! $isDir && in_array($extension, self::IMAGE_EXTENSIONS, true),
                'isArchive' => ! $isDir && $extension === 'zip',
                'isEditable' => ! $isDir && ($extension === '' || in_array($extension, self::EDITABLE_EXTENSIONS, true) || str_starts_with($name, '.')),
                'size' => is_file($fullPath) ? (int) filesize($fullPath) : null,
                'modifiedAt' => date(DATE_ATOM, filemtime($fullPath) ?: time()),
                'permissions' => substr(sprintf('%o', fileperms($fullPath) ?: 0), -4),
            ];
        }

        if ($search !== '') {
            $items = array_values(array_filter($items, fn ($item) => str_contains(mb_strtolower($item['name']), mb_strtolower($search))));
        }

        usort($items, function ($a, $b) use ($sort) {
            if ($sort === 'size') {
                return [$a['type'] !== 'folder', ($b['size'] ?? -1)] <=> [$b['type'] !== 'folder', ($a['size'] ?? -1)];
            }
            if ($sort === 'modified') {
                return [$a['type'] !== 'folder', strcmp($b['modifiedAt'], $a['modifiedAt'])] <=> [$b['type'] !== 'folder', 0];
            }
            if ($sort === 'type') {
                return [$a['type'] !== 'folder', $a['extension'], strtolower($a['name'])] <=> [$b['type'] !== 'folder', $b['extension'], strtolower($b['name'])];
            }

            return [$a['type'] !== 'folder', strtolower($a['name'])] <=> [$b['type'] !== 'folder', strtolower($b['name'])];
        });

        return $items;
    }

    public function folderTree(string $username, int $maxDepth = 3, int $maxNodes = 250): array
    {
        try {
            $root = $this->resolve($username);
            if (! is_dir($root) || ! is_readable($root)) {
                return [];
            }
        } catch (\Throwable) {
            return [];
        }

        $count = 0;

        return $this->scanFolderTree($root, '', 0, $maxDepth, $maxNodes, $count);
    }

    private function scanFolderTree(string $directory, string $prefix, int $depth, int $maxDepth, int $maxNodes, int &$count): array
    {
        if ($depth >= $maxDepth || $count >= $maxNodes) {
            return [];
        }

        $nodes = [];
        $entries = scandir($directory) ?: [];
        natcasesort($entries);

        foreach ($entries as $entry) {
            if ($entry === '.' || $entry === '..' || $entry === '.git' || $entry === 'node_modules') {
                continue;
            }
            if ($count >= $maxNodes) {
                break;
            }
            $full = $directory.'/'.$entry;
            if (is_link($full) || ! is_dir($full) || ! is_readable($full)) {
                continue;
            }
            $count++;
            $relative = $prefix === '' ? $entry : $prefix.'/'.$entry;
            $nodes[] = [
                'name' => $entry,
                'path' => $relative,
                'children' => $this->scanFolderTree($full, $relative, $depth + 1, $maxDepth, $maxNodes, $count),
            ];
        }

        return $nodes;
    }

    public function read(string $username, string $path): string
    {
        $file = $this->resolve($username, $path);
        if (! is_file($file) || ! is_readable($file) || filesize($file) > 1_000_000) {
            throw new RuntimeException('File tidak tersedia untuk diedit atau melebihi batas 1 MB.');
        }

        return (string) file_get_contents($file);
    }

    public function preview(string $username, string $path): array
    {
        $file = $this->resolve($username, $path);
        if (! is_file($file) || ! is_readable($file) || filesize($file) > 10_000_000) {
            throw new RuntimeException('Pratinjau tidak tersedia atau melebihi batas 10 MB.');
        }

        $mime = mime_content_type($file) ?: '';
        if (! in_array($mime, ['image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/bmp'], true)) {
            throw new RuntimeException('Tipe file ini tidak mendukung pratinjau gambar.');
        }

        return ['path' => $file, 'mime' => $mime];
    }

    public function write(string $username, string $path, string $contents): void
    {
        if (strlen($contents) > 1_000_000) {
            throw new RuntimeException('Batas ukuran edit file adalah 1 MB.');
        }
        $file = $this->resolve($username, $path, true);
        $parent = dirname($file);
        if (! is_dir($parent) || ! is_writable($parent)) {
            throw new RuntimeException('Direktori tidak dapat ditulis.');
        }
        if (file_exists($file) && ! is_file($file)) {
            throw new RuntimeException('Path bukan file biasa.');
        }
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
            if (is_resource($source)) {
                fclose($source);
            }
            if (is_resource($target)) {
                fclose($target);
            }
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
        if (! mkdir($directory, 0770) && ! is_dir($directory)) {
            throw new RuntimeException('Folder gagal dibuat.');
        }
    }

    public function rename(string $username, string $path, string $newName): void
    {
        if ($newName === '' || $newName === '.' || $newName === '..' || str_contains($newName, '/') || str_contains($newName, '\\')) {
            throw new RuntimeException('Nama baru tidak valid.');
        }
        $source = $this->resolve($username, $path);
        $parent = dirname(str_replace('\\', '/', trim($path, '/')));
        $relativeTarget = ($parent === '.' || $parent === '') ? $newName : $parent.'/'.$newName;
        $target = $this->resolve($username, $relativeTarget, true);
        if (file_exists($target)) {
            throw new RuntimeException('Nama tujuan sudah digunakan.');
        }
        if (! rename($source, $target)) {
            throw new RuntimeException('Gagal mengganti nama.');
        }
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
        if (is_link($source) || file_exists($target)) {
            throw new RuntimeException('Sumber atau tujuan tidak valid.');
        }
        if (is_file($source)) {
            if (! copy($source, $target)) {
                throw new RuntimeException('File gagal disalin.');
            }
            chmod($target, 0660);

            return;
        }
        if (! is_dir($source)) {
            throw new RuntimeException('Folder tidak ditemukan.');
        }
        $this->copyDirectory($source, $target);
    }

    public function move(string $username, string $path, string $destination): void
    {
        $source = $this->resolve($username, $path);
        $target = $this->resolve($username, $destination, true);
        if (is_link($source) || file_exists($target)) {
            throw new RuntimeException('Sumber atau tujuan tidak valid.');
        }
        if (! rename($source, $target)) {
            throw new RuntimeException('Gagal memindahkan item.');
        }
    }

    public function compress(string $username, array $relativePaths, string $archiveRelativePath): void
    {
        if (! class_exists(ZipArchive::class)) {
            throw new RuntimeException('Ekstensi ZIP PHP tidak tersedia di server.');
        }
        if ($relativePaths === []) {
            throw new RuntimeException('Pilih minimal satu file atau folder untuk dikompres.');
        }
        if (! str_ends_with(strtolower($archiveRelativePath), '.zip')) {
            $archiveRelativePath .= '.zip';
        }

        $archiveFile = $this->resolve($username, $archiveRelativePath, true);
        if (file_exists($archiveFile)) {
            throw new RuntimeException('File arsip tujuan sudah ada.');
        }
        $parent = dirname($archiveFile);
        if (! is_dir($parent) || ! is_writable($parent)) {
            throw new RuntimeException('Direktori tujuan arsip tidak dapat ditulis.');
        }

        $zip = new ZipArchive();
        if ($zip->open($archiveFile, ZipArchive::CREATE | ZipArchive::EXCL) !== true) {
            throw new RuntimeException('Gagal membuat file arsip ZIP.');
        }

        $totalBytes = 0;
        $maxBytes = 52_428_800; // 50 MB
        try {
            foreach ($relativePaths as $relativePath) {
                $source = $this->resolve($username, (string) $relativePath);
                $baseName = basename($source);
                if (is_file($source)) {
                    $totalBytes += (int) filesize($source);
                    if ($totalBytes > $maxBytes) {
                        throw new RuntimeException('Total ukuran item melebihi batas kompresi 50 MB.');
                    }
                    $zip->addFile($source, $baseName);
                } elseif (is_dir($source)) {
                    $this->addDirectoryToZip($zip, $source, $baseName, $totalBytes, $maxBytes);
                }
            }
            $zip->close();
            chmod($archiveFile, 0660);
        } catch (\Throwable $exception) {
            $zip->close();
            @unlink($archiveFile);
            throw $exception;
        }
    }

    public function extract(string $username, string $archivePath, string $destinationDir = ''): int
    {
        if (! class_exists(ZipArchive::class)) {
            throw new RuntimeException('Ekstensi ZIP PHP tidak tersedia di server.');
        }

        $archiveFile = $this->resolve($username, $archivePath);
        if (! is_file($archiveFile) || ! is_readable($archiveFile)) {
            throw new RuntimeException('File arsip ZIP tidak ditemukan.');
        }
        $targetDir = $this->resolve($username, $destinationDir, true);
        if (! is_dir($targetDir) && ! mkdir($targetDir, 0770, true)) {
            throw new RuntimeException('Folder tujuan ekstrak gagal dibuat.');
        }
        if (! is_writable($targetDir)) {
            throw new RuntimeException('Folder tujuan ekstrak tidak dapat ditulis.');
        }

        $zip = new ZipArchive();
        if ($zip->open($archiveFile) !== true) {
            throw new RuntimeException('Arsip ZIP rusak atau tidak valid.');
        }

        $maxFiles = 1000;
        $maxTotalBytes = 52_428_800; // 50 MB
        $totalBytes = 0;
        $extracted = 0;

        try {
            if ($zip->numFiles > $maxFiles) {
                throw new RuntimeException("Arsip melebihi batas maksimal {$maxFiles} item.");
            }

            $realRoot = realpath($this->root($username));
            for ($i = 0; $i < $zip->numFiles; $i++) {
                $stat = $zip->statIndex($i);
                if ($stat === false) {
                    continue;
                }
                $entryName = str_replace('\\', '/', $stat['name']);
                if (str_contains($entryName, "\0") || str_starts_with($entryName, '/')) {
                    throw new RuntimeException('Arsip mengandung path absolut yang tidak diizinkan.');
                }
                $parts = array_values(array_filter(explode('/', $entryName), fn ($p) => $p !== '' && $p !== '.'));
                if ($parts === [] || in_array('..', $parts, true)) {
                    throw new RuntimeException('Arsip mengandung path traversal (..) yang tidak diizinkan.');
                }

                // Reject symlinks encoded in Unix external attributes
                $opsys = 0;
                $attr = 0;
                if ($zip->getExternalAttributesIndex($i, $opsys, $attr) && $opsys === ZipArchive::OPSYS_UNIX) {
                    $mode = ($attr >> 16) & 0o170000;
                    if ($mode === 0o120000) {
                        throw new RuntimeException('Arsip mengandung symbolic link yang tidak diizinkan.');
                    }
                }

                $totalBytes += (int) ($stat['size'] ?? 0);
                if ($totalBytes > $maxTotalBytes) {
                    throw new RuntimeException('Total ukuran hasil ekstrak melebihi batas 50 MB.');
                }

                $destRelative = trim(($destinationDir !== '' ? trim($destinationDir, '/').'/' : '').implode('/', $parts), '/');
                $destPath = $this->resolve($username, $destRelative, true);

                if (str_ends_with($entryName, '/')) {
                    if (! is_dir($destPath)) {
                        mkdir($destPath, 0770, true);
                    }
                    continue;
                }

                $parentDir = dirname($destPath);
                if (! is_dir($parentDir)) {
                    mkdir($parentDir, 0770, true);
                }
                $realParent = realpath($parentDir);
                if ($realRoot === false || $realParent === false || (! str_starts_with($realParent, $realRoot.DIRECTORY_SEPARATOR) && $realParent !== $realRoot)) {
                    throw new RuntimeException('Path ekstrak keluar dari document root.');
                }

                $stream = $zip->getStream($stat['name']);
                if ($stream === false) {
                    throw new RuntimeException('Gagal membaca isi arsip ZIP.');
                }
                $out = fopen($destPath, 'wb');
                if ($out === false) {
                    fclose($stream);
                    throw new RuntimeException('Gagal menulis file hasil ekstrak.');
                }
                stream_copy_to_stream($stream, $out);
                fclose($stream);
                fclose($out);
                chmod($destPath, 0660);
                $extracted++;
            }
        } finally {
            $zip->close();
        }

        return $extracted;
    }

    public function download(string $username, string $path): string
    {
        $file = $this->resolve($username, $path);
        if (! is_file($file) || ! is_readable($file) || filesize($file) > 20_000_000) {
            throw new RuntimeException('File tidak tersedia atau melebihi batas unduh 20 MB.');
        }

        return $file;
    }

    private function addDirectoryToZip(ZipArchive $zip, string $directory, string $localPrefix, int &$totalBytes, int $maxBytes): void
    {
        $zip->addEmptyDir($localPrefix);
        foreach (scandir($directory) ?: [] as $entry) {
            if ($entry === '.' || $entry === '..') {
                continue;
            }
            $full = $directory.'/'.$entry;
            if (is_link($full)) {
                continue;
            }
            $local = $localPrefix.'/'.$entry;
            if (is_dir($full)) {
                $this->addDirectoryToZip($zip, $full, $local, $totalBytes, $maxBytes);
            } elseif (is_file($full)) {
                $totalBytes += (int) filesize($full);
                if ($totalBytes > $maxBytes) {
                    throw new RuntimeException('Total ukuran item melebihi batas kompresi 50 MB.');
                }
                $zip->addFile($full, $local);
            }
        }
    }

    private function copyDirectory(string $source, string $target): void
    {
        if (! mkdir($target, 0770)) {
            throw new RuntimeException('Folder tujuan gagal dibuat.');
        }
        foreach (scandir($source) ?: [] as $entry) {
            if ($entry === '.' || $entry === '..') {
                continue;
            }
            $from = $source.'/'.$entry;
            $to = $target.'/'.$entry;
            if (is_link($from)) {
                throw new RuntimeException('Folder berisi symbolic link; penyalinan dibatalkan.');
            }
            if (is_dir($from)) {
                $this->copyDirectory($from, $to);
            } else {
                copy($from, $to);
                chmod($to, 0660);
            }
        }
    }

    public function directorySizeBytes(string $username): int
    {
        try {
            $root = $this->resolve($username);
            if (! is_dir($root) || ! is_readable($root)) {
                return 0;
            }
            $bytes = 0;
            $iterator = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($root, \FilesystemIterator::SKIP_DOTS));
            foreach ($iterator as $item) {
                if ($item->isLink() || ! $item->isFile()) {
                    continue;
                }
                $bytes += (int) $item->getSize();
            }

            return $bytes;
        } catch (\Throwable) {
            return 0;
        }
    }

    public function pathSizeBytes(string $username, string $relativePath): int
    {
        try {
            $target = $this->resolve($username, $relativePath);
            if (is_link($target)) {
                return 0;
            }
            if (is_file($target)) {
                return (int) filesize($target);
            }
            if (! is_dir($target)) {
                return 0;
            }
            $bytes = 0;
            $iterator = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($target, \FilesystemIterator::SKIP_DOTS));
            foreach ($iterator as $item) {
                if ($item->isLink() || ! $item->isFile()) {
                    continue;
                }
                $bytes += (int) $item->getSize();
            }

            return $bytes;
        } catch (\Throwable) {
            return 0;
        }
    }

    public function zipUncompressedBytes(string $username, string $archivePath): int
    {
        if (! class_exists(ZipArchive::class)) {
            return 0;
        }
        $archiveFile = $this->resolve($username, $archivePath);
        if (! is_file($archiveFile) || ! is_readable($archiveFile)) {
            return 0;
        }
        $zip = new ZipArchive();
        if ($zip->open($archiveFile) !== true) {
            return 0;
        }
        $total = 0;
        try {
            for ($i = 0; $i < $zip->numFiles; $i++) {
                $stat = $zip->statIndex($i);
                if ($stat !== false) {
                    $total += (int) ($stat['size'] ?? 0);
                }
            }
        } finally {
            $zip->close();
        }

        return $total;
    }

    public function countFiles(string $username): ?int
    {
        try {
            $root = $this->resolve($username);
            if (! is_dir($root) || ! is_readable($root)) {
                return null;
            }
            $count = 0;
            $iterator = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($root, \FilesystemIterator::SKIP_DOTS));
            foreach ($iterator as $item) {
                if ($item->isLink()) {
                    continue;
                }
                if ($item->isFile()) {
                    $count++;
                }
            }

            return $count;
        } catch (\Throwable) {
            return null;
        }
    }

    private function removeDirectory(string $directory): void
    {
        foreach (scandir($directory) ?: [] as $entry) {
            if ($entry === '.' || $entry === '..') {
                continue;
            }
            $path = $directory.'/'.$entry;
            if (is_link($path)) {
                throw new RuntimeException('Folder berisi symbolic link; penghapusan dibatalkan.');
            }
            if (is_dir($path)) {
                $this->removeDirectory($path);
            } else {
                unlink($path);
            }
        }
        rmdir($directory);
    }
}
