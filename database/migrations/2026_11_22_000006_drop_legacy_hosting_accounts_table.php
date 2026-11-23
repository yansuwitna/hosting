<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::dropIfExists('hosting_accounts');
    }

    public function down(): void
    {
        // Legacy table intentionally remains removed; new hosting resources live in tbl_domain.
    }
};
