<?php

namespace App\Services;

class RuntimeCatalog
{
    /**
     * Detect installed PHP-FPM versions on this server.
     *
     * @return array<int, array{version: string, label: string, binary: string}>
     */
    public function phpVersions(): array
    {
        $versions = [];

        // 1. Debian / Ubuntu multi-version layout (/etc/php/<ver>/fpm + /usr/sbin/php-fpm<ver>)
        foreach (glob('/etc/php/*/fpm', GLOB_ONLYDIR) ?: [] as $dir) {
            $version = basename(dirname($dir));
            if (! preg_match('/^\d+\.\d+$/', $version)) {
                continue;
            }
            $binary = "/usr/sbin/php-fpm{$version}";
            if (! is_executable($binary)) {
                continue;
            }
            $versions[$version] = [
                'version' => $version,
                'label' => "PHP {$version}",
                'binary' => $binary,
            ];
        }

        // 2. RHEL / Rocky / Alma / Fedora Remi SCL multi-version layout (/etc/opt/remi/php<XY>/php-fpm.d)
        foreach (glob('/etc/opt/remi/php*/php-fpm.d', GLOB_ONLYDIR) ?: [] as $dir) {
            $slug = basename(dirname($dir));
            if (! preg_match('/^php(\d)(\d+)$/', $slug, $match)) {
                continue;
            }
            $version = "{$match[1]}.{$match[2]}";
            $binary = "/opt/remi/{$slug}/root/usr/sbin/php-fpm";
            if (! is_executable($binary)) {
                continue;
            }
            $versions[$version] ??= [
                'version' => $version,
                'label' => "PHP {$version}",
                'binary' => $binary,
            ];
        }

        // 3. Single-version distro layout (RHEL/Fedora default, Arch Linux, openSUSE)
        foreach (['/usr/sbin/php-fpm', '/usr/bin/php-fpm'] as $binary) {
            if (! is_file($binary) || ! is_executable($binary)) {
                continue;
            }
            $output = @shell_exec(escapeshellarg($binary).' -v 2>/dev/null');
            if (is_string($output) && preg_match('/PHP\s+(\d+\.\d+)\.\d+/', $output, $match)) {
                $version = $match[1];
                $versions[$version] ??= [
                    'version' => $version,
                    'label' => "PHP {$version}",
                    'binary' => $binary,
                ];
            }
        }

        if ($versions === []) {
            $majorMinor = PHP_MAJOR_VERSION.'.'.PHP_MINOR_VERSION;
            $fallbackBin = is_executable("/usr/sbin/php-fpm{$majorMinor}")
                ? "/usr/sbin/php-fpm{$majorMinor}"
                : (is_executable('/usr/sbin/php-fpm') ? '/usr/sbin/php-fpm' : '/usr/bin/php-fpm');
            $versions[$majorMinor] = [
                'version' => $majorMinor,
                'label' => "PHP {$majorMinor}",
                'binary' => $fallbackBin,
            ];
        }

        uksort($versions, fn (string $a, string $b) => version_compare($b, $a));

        return array_values($versions);
    }

    /**
     * Detect installed Node.js versions on this server.
     *
     * @return array<int, array{version: string, fullVersion: string, label: string, binary: string}>
     */
    public function nodeVersions(): array
    {
        $candidates = array_values(array_unique(array_merge(
            ['/usr/bin/node', '/usr/local/bin/node'],
            glob('/opt/node-*/bin/node') ?: [],
            glob('/usr/local/node-*/bin/node') ?: [],
        )));

        $versions = [];
        foreach ($candidates as $binary) {
            if (! is_file($binary) || ! is_executable($binary)) {
                continue;
            }
            $output = @shell_exec(escapeshellarg($binary).' -v 2>/dev/null');
            if (! is_string($output) || ! preg_match('/^v((\d+)\.\d+\.\d+)/', trim($output), $match)) {
                continue;
            }
            $major = $match[2];
            $full = $match[1];
            if (! isset($versions[$major])) {
                $versions[$major] = [
                    'version' => $major,
                    'fullVersion' => $full,
                    'label' => "Node.js {$major} (v{$full})",
                    'binary' => $binary,
                ];
            }
        }

        uksort($versions, fn (string $a, string $b) => version_compare($b, $a));

        return array_values($versions);
    }

    public function available(): array
    {
        $php = $this->phpVersions();
        $node = $this->nodeVersions();

        return [
            'php' => $php,
            'node' => $node,
            'defaultPhp' => $php[0]['version'] ?? '8.3',
            'defaultNode' => $node[0]['version'] ?? null,
        ];
    }

    public function normalizeVersion(string $runtime, ?string $requested): ?string
    {
        if ($runtime === 'static') {
            return null;
        }

        $list = $runtime === 'php' ? $this->phpVersions() : $this->nodeVersions();
        $allowed = array_column($list, 'version');
        if ($allowed === []) {
            return null;
        }

        if ($requested !== null && $requested !== '' && in_array($requested, $allowed, true)) {
            return $requested;
        }

        return $allowed[0];
    }

    public function isVersionAllowed(string $runtime, ?string $requested): bool
    {
        if ($runtime === 'static') {
            return true;
        }

        $list = $runtime === 'php' ? $this->phpVersions() : $this->nodeVersions();
        $allowed = array_column($list, 'version');
        if ($allowed === []) {
            return false;
        }

        if ($requested === null || $requested === '') {
            return true;
        }

        return in_array($requested, $allowed, true);
    }

    public function isLocalPortOpen(?int $port): bool
    {
        if ($port === null || $port < 1 || $port > 65535) {
            return false;
        }

        foreach (["tcp://127.0.0.1:{$port}", "tcp://[::1]:{$port}"] as $target) {
            $socket = @stream_socket_client($target, $errno, $errstr, 0.2);
            if (is_resource($socket)) {
                fclose($socket);

                return true;
            }
        }

        return false;
    }
}
