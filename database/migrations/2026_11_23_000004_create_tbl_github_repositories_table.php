<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('tbl_github_repositories', function (Blueprint $table): void {
            $table->id();
            $table->string('username', 50);
            $table->string('repository_url', 255);
            $table->string('branch', 100);
            $table->string('document_root', 180);
            $table->timestamp('last_pulled_at')->nullable();
            $table->timestamps();
            $table->unique(['username', 'document_root']);
            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('tbl_github_repositories');
    }
};
