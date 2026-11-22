<?php

namespace App\Http\Controllers;

use Illuminate\Http\Request;
use Inertia\Inertia;
use Inertia\Response;

class SiteController extends Controller
{
    public function __invoke(Request $request): Response
    {
        $account = $request->user()->hostingAccounts()->firstOrFail();

        return Inertia::render('Sites/Show', [
            'account' => [
                'username' => $account->username,
                'subdomain' => $account->subdomain,
                'runtime' => $account->runtime,
                'status' => $account->status,
                'diskQuotaMb' => $account->disk_quota_mb,
                'databaseName' => $account->database_name,
                'databaseUsername' => $account->database_username,
            ],
        ]);
    }
}
