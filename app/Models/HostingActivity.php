<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class HostingActivity extends Model
{
    protected $table = 'tbl_aktivitas';

    public const UPDATED_AT = null;

    protected $fillable = ['username', 'aktivitas', 'deskripsi'];

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
