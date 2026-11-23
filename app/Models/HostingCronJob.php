<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class HostingCronJob extends Model
{
    protected $table = 'tbl_cron_jobs';

    protected $fillable = [
        'username',
        'name',
        'schedule',
        'working_dir',
        'command',
        'is_active',
        'last_run_at',
        'last_status',
        'last_output',
    ];

    protected $casts = [
        'is_active' => 'boolean',
        'last_run_at' => 'datetime',
    ];

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
