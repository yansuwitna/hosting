<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('tbl_phpmyadmin_sso_tokens', function ($table): void {
            $table->dropForeign(['database_id']);
        });

        DB::statement('ALTER TABLE tbl_phpmyadmin_sso_tokens MODIFY database_id BIGINT UNSIGNED NULL');

        Schema::table('tbl_phpmyadmin_sso_tokens', function ($table): void {
            $table->foreign('database_id')->references('id')->on('tbl_database')->cascadeOnDelete();
        });
    }

    public function down(): void
    {
        DB::table('tbl_phpmyadmin_sso_tokens')->whereNull('database_id')->delete();

        Schema::table('tbl_phpmyadmin_sso_tokens', function ($table): void {
            $table->dropForeign(['database_id']);
        });

        DB::statement('ALTER TABLE tbl_phpmyadmin_sso_tokens MODIFY database_id BIGINT UNSIGNED NOT NULL');

        Schema::table('tbl_phpmyadmin_sso_tokens', function ($table): void {
            $table->foreign('database_id')->references('id')->on('tbl_database')->cascadeOnDelete();
        });
    }
};
