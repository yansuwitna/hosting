<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class GitHubRepository extends Model
{
    protected $table = 'tbl_github_repositories';

    protected $fillable = ['username', 'repository_url', 'branch', 'document_root', 'last_pulled_at'];

    protected function casts(): array
    {
        return ['last_pulled_at' => 'datetime'];
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
