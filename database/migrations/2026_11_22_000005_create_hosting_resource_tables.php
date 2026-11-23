<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('tbl_domain', function (Blueprint $table) {
            $table->id();
            $table->string('username', 50);
            $table->string('subdomain', 63);
            $table->string('root_domain', 253);
            $table->string('document_root', 255);
            $table->enum('status', ['pending', 'active', 'suspended', 'failed'])->default('pending')->index();
            $table->enum('ssl_status', ['unavailable', 'pending', 'active', 'failed'])->default('unavailable');
            $table->timestamps();
            $table->unique(['root_domain', 'subdomain']);
            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });

        Schema::create('tbl_database', function (Blueprint $table) {
            $table->id();
            $table->string('username', 50);
            $table->string('database_name', 64)->unique();
            $table->string('database_username', 32)->unique();
            $table->text('database_password');
            $table->timestamps();
            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });

        Schema::create('tbl_aktivitas', function (Blueprint $table) {
            $table->id();
            $table->string('username', 50)->index();
            $table->string('aktivitas', 80);
            $table->text('deskripsi')->nullable();
            $table->timestamp('created_at')->useCurrent();
            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });

        Schema::create('tbl_pengaturan_hosting', function (Blueprint $table) {
            $table->id();
            $table->string('username', 50)->unique();
            $table->unsignedBigInteger('disk_quota')->default(1024);
            $table->unsignedBigInteger('disk_used')->default(0);
            $table->unsignedSmallInteger('database_quota')->default(5);
            $table->unsignedSmallInteger('domain_quota')->default(5);
            $table->enum('status', ['aktif', 'suspended'])->default('aktif')->index();
            $table->timestamps();
            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('tbl_pengaturan_hosting');
        Schema::dropIfExists('tbl_aktivitas');
        Schema::dropIfExists('tbl_database');
        Schema::dropIfExists('tbl_domain');
    }
};
