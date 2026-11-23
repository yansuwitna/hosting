<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class HostingDatabaseAccount extends Model
{
    protected $table = 'tbl_database_account';

    protected $primaryKey = 'username';

    public $incrementing = false;

    protected $keyType = 'string';

    protected $fillable = ['username', 'database_username', 'database_password'];

    protected $hidden = ['database_password'];

    protected function casts(): array
    {
        return ['database_password' => 'encrypted'];
    }

    public function user(): BelongsTo
    {
        return $this->belongsTo(PortalUser::class, 'username', 'username');
    }
}
