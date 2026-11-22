<?php

use Illuminate\Support\Facades\Artisan;

Artisan::command('about:hosting', function () {
    $this->comment('Hosting panel foundation is installed.');
})->purpose('Display hosting panel information');
