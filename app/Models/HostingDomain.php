<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class HostingDomain extends Model
{
    protected $table = 'tbl_domain';

    protected $fillable = ['username', 'subdomain', 'root_domain', 'document_root', 'runtime', 'node_port', 'status', 'ssl_status'];

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
