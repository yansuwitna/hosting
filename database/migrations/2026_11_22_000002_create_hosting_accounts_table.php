<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('hosting_accounts', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->unique()->constrained()->cascadeOnDelete();
            $table->string('username', 32)->unique();
            $table->string('subdomain', 50)->unique();
            $table->string('runtime', 16)->default('static');
            $table->string('status', 24)->default('pending')->index();
            $table->unsignedInteger('disk_quota_mb')->default(1024);
            $table->string('database_name')->nullable();
            $table->string('database_username')->nullable();
            $table->longText('database_password')->nullable();
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('hosting_accounts');
    }
};
