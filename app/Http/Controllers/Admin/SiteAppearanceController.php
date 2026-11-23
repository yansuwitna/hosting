<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\SiteSetting;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Storage;
use Inertia\Inertia;
use Inertia\Response;

class SiteAppearanceController extends Controller
{
    public const DEFAULTS = [
        'site_name' => 'Hostpanel',
        'site_tagline' => 'Cloud hosting',
        'hero_title' => 'Your Digital World Starts Here',
        'hero_description' => 'Platform hosting modern untuk mengelola website, subdomain, dan layanan digital dengan mudah, cepat, dan aman.',
        'about_title' => 'One Platform, Multiple Possibilities',
        'about_description' => 'Kelola kebutuhan hosting dan website Anda dalam satu platform yang terintegrasi.',
        'cta_title' => 'Ready to Build Your Digital Presence?',
        'cta_description' => 'Mulai kelola website dan subdomain Anda melalui platform hosting kami.',
        'logo_path' => '',
        'hero_image_path' => '',
        'about_image_path' => '',
        'favicon_path' => '',
    ];

    public function edit(Request $request): Response
    {
        $settings = SiteSetting::query()->pluck('value', 'key')->all();
        $settings = array_merge(self::DEFAULTS, $settings);
        $admin = $request->user('admin')->only('username', 'nama', 'email');

        return Inertia::render('Admin/Appearance/Edit', [
            'admin' => $admin,
            'settings' => $settings,
            'assetUrls' => collect(['logo', 'hero_image', 'about_image', 'favicon'])
                ->mapWithKeys(fn (string $key) => [$key => filled($settings[$key.'_path']) ? Storage::disk('public')->url($settings[$key.'_path']) : null])
                ->all(),
        ]);
    }

    public function update(Request $request): RedirectResponse
    {
        $validated = $request->validate([
            'site_name' => ['required', 'string', 'max:80'],
            'site_tagline' => ['nullable', 'string', 'max:120'],
            'hero_title' => ['required', 'string', 'max:160'],
            'hero_description' => ['required', 'string', 'max:500'],
            'about_title' => ['required', 'string', 'max:160'],
            'about_description' => ['required', 'string', 'max:500'],
            'cta_title' => ['required', 'string', 'max:160'],
            'cta_description' => ['required', 'string', 'max:500'],
            'logo' => ['nullable', 'image', 'mimes:png,jpg,jpeg,webp', 'max:4096'],
            'hero_image' => ['nullable', 'image', 'mimes:png,jpg,jpeg,webp', 'max:6144'],
            'about_image' => ['nullable', 'image', 'mimes:png,jpg,jpeg,webp', 'max:6144'],
            'favicon' => ['nullable', 'image', 'mimes:png,jpg,jpeg,webp', 'max:2048'],
        ]);

        foreach (array_keys(self::DEFAULTS) as $key) {
            if (array_key_exists($key, $validated)) {
                SiteSetting::query()->updateOrCreate(['key' => $key], ['value' => $validated[$key] ?? '']);
            }
        }

        foreach (['logo', 'hero_image', 'about_image', 'favicon'] as $asset) {
            if (! $request->hasFile($asset)) {
                continue;
            }

            $pathKey = $asset.'_path';
            $oldPath = SiteSetting::query()->whereKey($pathKey)->value('value');
            $path = $request->file($asset)->store('site-assets', 'public');
            SiteSetting::query()->updateOrCreate(['key' => $pathKey], ['value' => $path]);

            if ($oldPath) {
                Storage::disk('public')->delete($oldPath);
            }
        }

        return back()->with('status', 'Tampilan halaman utama berhasil diperbarui.');
    }
}
