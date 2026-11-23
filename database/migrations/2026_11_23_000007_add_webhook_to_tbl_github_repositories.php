<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('tbl_github_repositories', function (Blueprint $table): void {
            $table->string('webhook_token', 64)->nullable()->unique()->after('last_pulled_at');
            $table->text('webhook_secret')->nullable()->after('webhook_token');
            $table->timestamp('last_webhook_at')->nullable()->after('webhook_secret');
            $table->string('last_webhook_status', 20)->nullable()->after('last_webhook_at');
            $table->string('last_webhook_message', 255)->nullable()->after('last_webhook_status');
        });
    }

    public function down(): void
    {
        Schema::table('tbl_github_repositories', function (Blueprint $table): void {
            $table->dropUnique(['webhook_token']);
            $table->dropColumn(['webhook_token', 'webhook_secret', 'last_webhook_at', 'last_webhook_status', 'last_webhook_message']);
        });
    }
};
