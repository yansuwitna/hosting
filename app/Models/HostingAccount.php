<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class HostingAccount extends Model
{
    protected $fillable = [
        'user_id',
        'username',
        'subdomain',
        'runtime',
        'status',
        'disk_quota_mb',
        'database_name',
        'database_username',
        'database_password',
    ];

    protected function casts(): array
    {
        return [
            'database_password' => 'encrypted',
        ];
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(User::class);
    }
}
