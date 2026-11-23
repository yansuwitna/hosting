<?php

namespace App\Http\Controllers;

use App\Http\Controllers\Admin\SiteAppearanceController;
use App\Models\SiteSetting;
use Inertia\Inertia;
use Inertia\Response;
use Illuminate\Support\Facades\Storage;

class HomeController extends Controller
{
    public function __invoke(): Response
    {
        $settings = array_merge(SiteAppearanceController::DEFAULTS, SiteSetting::query()->pluck('value', 'key')->all());

        foreach (['logo', 'hero_image', 'about_image', 'favicon'] as $asset) {
            $path = $settings[$asset.'_path'] ?? '';
            $settings[$asset.'_url'] = filled($path) ? Storage::disk('public')->url($path) : null;
        }

        return Inertia::render('Home', ['site' => $settings]);
    }
}
