<?php

namespace App\Http\Controllers\Admin;

use App\Http\Controllers\Controller;
use App\Models\PortalUser;
use App\Models\HostingActivity;
use App\Models\HostingSettings;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Facades\DB;
use Illuminate\Validation\Rule;
use Inertia\Inertia;
use Inertia\Response;

class PortalUserController extends Controller
{
    public function index(Request $request): Response
    {
        $validated = $request->validate([
            'search' => ['nullable', 'string', 'max:100'],
            'status' => ['nullable', Rule::in(['aktif', 'nonaktif'])],
            'sort' => ['nullable', Rule::in(['newest', 'oldest'])],
        ]);

        $query = PortalUser::query()->select(['username', 'nama', 'email', 'status', 'created_at']);

        if ($search = trim((string) ($validated['search'] ?? ''))) {
            $query->where(function ($builder) use ($search): void {
                $term = '%'.$search.'%';
                $builder->where('username', 'like', $term)
                    ->orWhere('nama', 'like', $term)
                    ->orWhere('email', 'like', $term);
            });
        }

        if (! empty($validated['status'])) {
            $query->where('status', $validated['status']);
        }

        $query->orderBy('created_at', ($validated['sort'] ?? 'newest') === 'oldest' ? 'asc' : 'desc');

        return Inertia::render('Admin/Users/Index', [
            'admin' => $request->user('admin')->only('username', 'nama', 'email'),
            'users' => $query->paginate(10)->withQueryString(),
            'filters' => [
                'search' => $validated['search'] ?? '',
                'status' => $validated['status'] ?? '',
                'sort' => $validated['sort'] ?? 'newest',
            ],
        ]);
    }

    public function create(Request $request): Response
    {
        return Inertia::render('Admin/Users/Create', [
            'admin' => $request->user('admin')->only('username', 'nama', 'email'),
        ]);
    }

    public function store(Request $request): RedirectResponse
    {
        $data = $request->validate([
            'nama' => ['required', 'string', 'max:100'],
            'username' => ['required', 'string', 'max:50', 'regex:/^[a-zA-Z0-9_][a-zA-Z0-9_.-]{2,49}$/', 'unique:tbl_pengguna,username'],
            'email' => ['required', 'string', 'email', 'max:100', 'unique:tbl_pengguna,email'],
            'password' => ['required', 'string', 'min:8', 'confirmed'],
            'status' => ['required', Rule::in(['aktif', 'nonaktif'])],
        ], [
            'username.regex' => 'Username harus 3–50 karakter, diawali huruf/angka/garis bawah, dan hanya berisi huruf, angka, titik, garis bawah, atau strip.',
            'password.confirmed' => 'Konfirmasi password tidak cocok.',
        ]);

        // The model's hashed cast stores only a bcrypt/Argon2 hash.
        DB::transaction(function () use ($data): void {
            $user = PortalUser::query()->create($data);
            HostingSettings::query()->create(['username' => $user->username]);
            HostingActivity::query()->create([
                'username' => $user->username,
                'aktivitas' => 'akun_dibuat',
                'deskripsi' => 'Akun pengguna hosting dibuat oleh administrator.',
            ]);
        });

        return redirect()->route('admin.users.index')->with('status', 'Pengguna berhasil didaftarkan.');
    }

    public function checkAvailability(Request $request): JsonResponse
    {
        $validator = Validator::make($request->query(), [
            'username' => ['nullable', 'string', 'max:50', 'regex:/^[a-zA-Z0-9_][a-zA-Z0-9_.-]{2,49}$/'],
            'email' => ['nullable', 'string', 'email', 'max:100'],
        ]);

        if ($validator->fails()) {
            return response()->json(['errors' => $validator->errors()], 422);
        }

        $data = $validator->validated();
        $availability = [];

        if (! empty($data['username'])) {
            $availability['username'] = ! PortalUser::query()->where('username', $data['username'])->exists();
        }

        if (! empty($data['email'])) {
            $availability['email'] = ! PortalUser::query()->where('email', $data['email'])->exists();
        }

        return response()->json(['available' => $availability]);
    }
}
