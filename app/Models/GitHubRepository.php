<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class GitHubRepository extends Model
{
    protected $table = 'tbl_github_repositories';

    protected $fillable = [
        'username',
        'repository_url',
        'branch',
        'document_root',
        'last_pulled_at',
        'webhook_token',
        'webhook_secret',
        'last_webhook_at',
        'last_webhook_status',
        'last_webhook_message',
    ];

    protected $hidden = ['webhook_secret'];

    protected function casts(): array
    {
        return [
            'last_pulled_at' => 'datetime',
            'last_webhook_at' => 'datetime',
            'webhook_secret' => 'encrypted',
        ];
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
