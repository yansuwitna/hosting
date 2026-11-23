<?php

namespace App\Services;

use RuntimeException;

class HostingProvisioner
{
    public function request(array $payload): array
    {
        $socketPath = config('hosting.provisioner_socket');
        $connection = @stream_socket_client('unix://'.$socketPath, $errorCode, $errorMessage, 3);

        if (! is_resource($connection)) {
            throw new RuntimeException('Layanan provisioning tidak tersedia.');
        }

        stream_set_timeout($connection, ($payload['action'] ?? null) === 'delete_user' ? 300 : 20);
        $encoded = json_encode($payload, JSON_THROW_ON_ERROR);
        if (strlen($encoded) > 1_000_000) {
            fclose($connection);
            throw new RuntimeException('Permintaan melebihi batas ukuran.');
        }

        fwrite($connection, $encoded."\n");
        $response = fgets($connection, 1_048_577);
        $metadata = stream_get_meta_data($connection);
        fclose($connection);

        if (! is_string($response) || $metadata['timed_out']) {
            throw new RuntimeException('Worker provisioning tidak merespons.');
        }

        try {
            $result = json_decode($response, true, 32, JSON_THROW_ON_ERROR);
        } catch (\JsonException) {
            throw new RuntimeException('Worker mengembalikan respons yang tidak valid.');
        }

        if (! is_array($result) || ($result['ok'] ?? false) !== true) {
            throw new RuntimeException(is_string($result['error'] ?? null) ? $result['error'] : 'Operasi provisioning gagal.');
        }

        return $result;
    }
}
