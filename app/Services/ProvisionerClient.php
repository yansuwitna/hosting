<?php

namespace App\Services;

use RuntimeException;

class ProvisionerClient
{
    public function createAccount(array $account): array
    {
        $socketPath = config('hosting.provisioner_socket');
        $connection = @stream_socket_client('unix://'.$socketPath, $errorCode, $errorMessage, 3);

        if (! is_resource($connection)) {
            throw new RuntimeException('Provisioning service is unavailable.');
        }

        stream_set_timeout($connection, 35);
        $request = json_encode([
            'action' => 'create_account',
            'account_id' => $account['id'],
            'username' => $account['username'],
            'subdomain' => $account['subdomain'],
            'runtime' => $account['runtime'],
        ], JSON_THROW_ON_ERROR);

        if (fwrite($connection, $request."\n") === false) {
            fclose($connection);
            throw new RuntimeException('Could not send provisioning request.');
        }

        $response = fgets($connection, 32769);
        $metadata = stream_get_meta_data($connection);
        fclose($connection);

        if ($response === false || $metadata['timed_out']) {
            throw new RuntimeException('Provisioning service did not respond.');
        }

        try {
            $result = json_decode($response, true, 16, JSON_THROW_ON_ERROR);
        } catch (\JsonException) {
            throw new RuntimeException('Provisioning service returned an invalid response.');
        }

        if (! is_array($result) || ($result['ok'] ?? false) !== true) {
            throw new RuntimeException(is_string($result['error'] ?? null) ? $result['error'] : 'Provisioning failed.');
        }

        return $result;
    }
}
