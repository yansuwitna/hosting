<?php

namespace App\Http\Controllers;

use App\Models\HostingDatabase;
use App\Models\HostingDatabaseAccount;
use App\Models\PortalUser;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

class PhpMyAdminSsoController extends Controller
{
    public function consume(Request $request): JsonResponse
    {
        $data = $request->validate(['token' => ['required', 'string', 'regex:/^[a-f0-9]{64}$/']]);
        $tokenHash = hash('sha256', $data['token']);

        $credentials = DB::transaction(function () use ($tokenHash): ?array {
            $token = DB::table('tbl_phpmyadmin_sso_tokens')->where('token_hash', $tokenHash)->lockForUpdate()->first();
            if (! $token || $token->used_at !== null || now()->greaterThanOrEqualTo($token->expires_at)) {
                return null;
            }

            $user = PortalUser::query()->whereKey($token->username)->where('status', 'aktif')->first();
            $account = HostingDatabaseAccount::query()->where('username', $token->username)->first();
            $database = $token->database_id
                ? HostingDatabase::query()->where('username', $token->username)->find($token->database_id)
                : null;
            if (! $user || (! $account && ! $database)) {
                return null;
            }

            DB::table('tbl_phpmyadmin_sso_tokens')->where('id', $token->id)->update([
                'used_at' => now(),
                'updated_at' => now(),
            ]);

            return [
                'username' => $account?->database_username ?? $database->database_username,
                'password' => $account?->database_password ?? $database->database_password,
                'host' => 'localhost',
            ];
        });

        if ($credentials === null) {
            return response()->json(['message' => 'Token SSO tidak valid atau sudah kedaluwarsa.'], 401)
                ->header('Cache-Control', 'no-store, private');
        }

        return response()->json($credentials)
            ->header('Cache-Control', 'no-store, private')
            ->header('Pragma', 'no-cache');
    }
}
