<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class HostingSettings extends Model
{
    protected $table = 'tbl_pengaturan_hosting';

    protected $fillable = ['username', 'disk_quota', 'disk_used', 'database_quota', 'domain_quota', 'status'];

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
