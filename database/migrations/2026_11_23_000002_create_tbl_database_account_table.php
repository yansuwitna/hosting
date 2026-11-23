<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::create('tbl_database_account', function (Blueprint $table): void {
            $table->string('username', 50)->primary();
            $table->string('database_username', 32)->unique();
            $table->text('database_password');
            $table->timestamps();
            $table->foreign('username')->references('username')->on('tbl_pengguna')->cascadeOnDelete();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('tbl_database_account');
    }
};
