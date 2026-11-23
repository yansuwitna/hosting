<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('tbl_domain', function (Blueprint $table): void {
            $table->enum('runtime', ['php', 'node', 'static'])->default('php')->after('document_root');
            $table->string('runtime_version', 24)->nullable()->after('runtime');
            $table->unsignedSmallInteger('node_port')->nullable()->unique()->after('runtime_version');
        });
    }

    public function down(): void
    {
        Schema::table('tbl_domain', function (Blueprint $table): void {
            $table->dropUnique(['node_port']);
            $table->dropColumn(['runtime', 'runtime_version', 'node_port']);
        });
    }
};
