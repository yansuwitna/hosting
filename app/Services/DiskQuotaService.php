<?php

namespace App\Services;

use App\Models\HostingDatabase;
use App\Models\HostingSettings;
use RuntimeException;
use Throwable;

class DiskQuotaService
{
    public function __construct(
        private readonly HostingProvisioner $provisioner,
        private readonly TenantFileService $files,
    ) {}

    /**
     * Compute live disk usage (public_html files + MariaDB databases) for a user and sync disk_used (MB).
     *
     * @return array{
     *     filesBytes: int,
     *     databaseBytes: int,
     *     totalBytes: int,
     *     quotaBytes: int,
     *     quotaMb: int,
     *     usedMb: float,
     *     remainingBytes: int,
     *     percent: int,
     *     isOverQuota: bool,
     *     fileCount: int|null
     * }
     */
    public function usage(string $username, bool $syncSettings = true): array
    {
        $settings = HostingSettings::query()->firstOrCreate(['username' => $username]);
        $quotaMb = max(1, (int) ($settings->disk_quota ?: 1024));
        $quotaBytes = $quotaMb * 1_048_576;

        $databaseNames = HostingDatabase::query()
            ->where('username', $username)
            ->pluck('database_name')
            ->values()
            ->all();

        $filesBytes = 0;
        $databaseBytes = 0;
        $fileCount = null;

        try {
            $result = $this->provisioner->request([
                'action' => 'user_disk_usage',
                'username' => $username,
                'databases' => $databaseNames,
            ]);
            $filesBytes = max(0, (int) ($result['files_bytes'] ?? 0));
            $databaseBytes = max(0, (int) ($result['database_bytes'] ?? 0));
            $fileCount = isset($result['file_count']) ? (int) $result['file_count'] : null;
        } catch (Throwable) {
            $filesBytes = $this->files->directorySizeBytes($username);
            $fileCount = $this->files->countFiles($username);
        }

        $totalBytes = $filesBytes + $databaseBytes;
        $usedMbRounded = (int) ceil($totalBytes / 1_048_576);

        if ($syncSettings && (int) $settings->disk_used !== $usedMbRounded) {
            $settings->update(['disk_used' => $usedMbRounded]);
        }

        return [
            'filesBytes' => $filesBytes,
            'databaseBytes' => $databaseBytes,
            'totalBytes' => $totalBytes,
            'quotaBytes' => $quotaBytes,
            'quotaMb' => $quotaMb,
            'usedMb' => round($totalBytes / 1_048_576, 2),
            'remainingBytes' => max(0, $quotaBytes - $totalBytes),
            'percent' => min(100, (int) round(($totalBytes / max(1, $quotaBytes)) * 100)),
            'isOverQuota' => $totalBytes >= $quotaBytes,
            'fileCount' => $fileCount,
        ];
    }

    public function assertWithinQuota(string $username, int $incomingBytes = 0): void
    {
        $usage = $this->usage($username, false);
        $projected = $usage['totalBytes'] + max(0, $incomingBytes);

        if ($projected > $usage['quotaBytes']) {
            $usedLabel = $this->formatBytes($usage['totalBytes']);
            $quotaLabel = $this->formatBytes($usage['quotaBytes']);
            $incomingLabel = $incomingBytes > 0 ? ' (+'.$this->formatBytes($incomingBytes).')' : '';

            throw new RuntimeException(
                "Kuota disk akun terlampaui: terpakai {$usedLabel}{$incomingLabel} dari batas {$quotaLabel}. Hapus file lama atau hubungi administrator untuk menambah kuota."
            );
        }
    }

    public function formatBytes(int $bytes): string
    {
        if ($bytes < 1024) {
            return $bytes.' B';
        }
        if ($bytes < 1_048_576) {
            return number_format($bytes / 1024, 1).' KB';
        }
        if ($bytes < 1_073_741_824) {
            return number_format($bytes / 1_048_576, 1).' MB';
        }

        return number_format($bytes / 1_073_741_824, 2).' GB';
    }
}
