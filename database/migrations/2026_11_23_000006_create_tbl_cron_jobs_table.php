<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('tbl_cron_jobs', function (Blueprint $table): void {
            $table->id();
            $table->string('username', 50)->index();
            $table->string('name', 100);
            $table->string('schedule', 64);
            $table->string('working_dir', 180)->default('');
            $table->string('command', 500);
            $table->boolean('is_active')->default(true);
            $table->timestamp('last_run_at')->nullable();
            $table->string('last_status', 20)->nullable();
            $table->text('last_output')->nullable();
            $table->timestamps();

            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('tbl_cron_jobs');
    }
};
