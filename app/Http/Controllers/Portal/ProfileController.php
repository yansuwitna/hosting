<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Hash;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;

class ProfileController extends Controller
{
    public function show(Request $request): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/Profile', [
            'user' => $user->only('username', 'nama', 'email', 'status', 'created_at'),
        ]);
    }

    public function update(Request $request): RedirectResponse
    {
        $user = $request->user('portal');
        $data = $request->validate([
            'nama' => ['required', 'string', 'max:100'],
            'email' => ['required', 'email', 'max:100', Rule::unique('tbl_pengguna', 'email')->ignore($user->username, 'username')],
        ]);
        $user->update($data);
        HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'profil_diperbarui', 'deskripsi' => 'Informasi profil diperbarui.']);

        return back()->with('status', 'Profil berhasil diperbarui.');
    }

    public function changePassword(Request $request): RedirectResponse
    {
        $user = $request->user('portal');
        $data = $request->validate([
            'current_password' => ['required', 'string'],
            'password' => ['required', 'string', 'min:12', 'confirmed'],
        ]);

        if (! Hash::check($data['current_password'], $user->password)) {
            return back()->withErrors(['current_password' => 'Kata sandi saat ini tidak cocok.']);
        }

        $user->update(['password' => $data['password']]);
        HostingActivity::query()->create(['username' => $user->username, 'aktivitas' => 'password_diubah', 'deskripsi' => 'Kata sandi login diperbarui.']);

        return back()->with('status', 'Kata sandi berhasil diganti.');
    }
}
