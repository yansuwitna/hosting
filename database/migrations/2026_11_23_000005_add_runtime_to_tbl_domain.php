<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('tbl_domain', function (Blueprint $table): void {
            $table->enum('runtime', ['php', 'node'])->default('php')->after('document_root');
            $table->unsignedSmallInteger('node_port')->nullable()->unique()->after('runtime');
        });
    }

    public function down(): void
    {
        Schema::table('tbl_domain', function (Blueprint $table): void {
            $table->dropUnique(['node_port']);
            $table->dropColumn(['runtime', 'node_port']);
        });
    }
};
