<?php

namespace App\Models;

use Illuminate\Foundation\Auth\User as Authenticatable;
use Illuminate\Database\Eloquent\Relations\HasMany;
use Illuminate\Database\Eloquent\Relations\HasOne;

class PortalUser extends Authenticatable
{
    protected $table = 'tbl_pengguna';

    protected $primaryKey = 'username';

    public $incrementing = false;

    protected $keyType = 'string';

    protected $fillable = ['username', 'nama', 'email', 'password', 'status'];

    protected $hidden = ['password'];

    protected function casts(): array
    {
        return ['password' => 'hashed'];
    }

    public function domains(): HasMany
    {
        return $this->hasMany(HostingDomain::class, 'username', 'username');
    }

    public function hostingDatabases(): HasMany
    {
        return $this->hasMany(HostingDatabase::class, 'username', 'username');
    }

    public function activities(): HasMany
    {
        return $this->hasMany(HostingActivity::class, 'username', 'username');
    }

    public function hostingSettings(): HasOne
    {
        return $this->hasOne(HostingSettings::class, 'username', 'username');
    }
}
