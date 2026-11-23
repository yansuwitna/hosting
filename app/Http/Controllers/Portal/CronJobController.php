<?php

namespace App\Http\Controllers\Portal;

use App\Http\Controllers\Controller;
use App\Models\HostingActivity;
use App\Models\HostingCronJob;
use App\Services\HostingProvisioner;
use App\Services\TenantFileService;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Str;
use Inertia\Inertia;
use Inertia\Response;
use Throwable;

class CronJobController extends Controller
{
    private const MAX_JOBS_PER_USER = 20;

    public function index(Request $request, TenantFileService $files): Response
    {
        $user = $request->user('portal');

        return Inertia::render('Portal/CronJobs', [
            'user' => $user->only('username', 'nama', 'email', 'status'),
            'cronJobs' => HostingCronJob::query()
                ->where('username', $user->username)
                ->latest()
                ->get(),
            'folders' => $this->flattenFolders($files->folderTree($user->username, 2, 100)),
            'maxJobs' => self::MAX_JOBS_PER_USER,
            'publicHtmlRoot' => rtrim(config('hosting.public_root', '/home'), '/').'/'.$user->username.'/public_html',
        ]);
    }

    public function store(Request $request, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        if (HostingCronJob::query()->where('username', $user->username)->count() >= self::MAX_JOBS_PER_USER) {
            return back()->withErrors(['name' => 'Kuota maksimal '.self::MAX_JOBS_PER_USER.' cron job per akun telah tercapai.']);
        }

        $data = $this->validateJob($request);
        $job = HostingCronJob::query()->create([
            'username' => $user->username,
            'name' => $data['name'],
            'schedule' => $data['schedule'],
            'working_dir' => $data['working_dir'],
            'command' => $data['command'],
            'is_active' => $data['is_active'],
        ]);

        try {
            $this->syncUserCron($user->username, $provisioner);
        } catch (Throwable $exception) {
            $job->delete();
            report($exception);

            return back()->withErrors(['command' => 'Cron job gagal didaftarkan ke sistem: '.$exception->getMessage()]);
        }

        HostingActivity::query()->create([
            'username' => $user->username,
            'aktivitas' => 'cronjob_dibuat',
            'deskripsi' => Str::limit('Cron job "'.$job->name.'" ('.$job->schedule.') ditambahkan.', 240),
        ]);

        return back()->with('status', 'Cron job berhasil dibuat dan diaktifkan di sistem.');
    }

    public function update(Request $request, int $cronJob, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $job = HostingCronJob::query()->where('username', $user->username)->findOrFail($cronJob);
        $previous = $job->only(['name', 'schedule', 'working_dir', 'command', 'is_active']);

        $data = $this->validateJob($request);
        $job->update($data);

        try {
            $this->syncUserCron($user->username, $provisioner);
        } catch (Throwable $exception) {
            $job->update($previous);
            report($exception);

            return back()->withErrors(['command' => 'Cron job gagal diperbarui di sistem: '.$exception->getMessage()]);
        }

        HostingActivity::query()->create([
            'username' => $user->username,
            'aktivitas' => 'cronjob_diperbarui',
            'deskripsi' => Str::limit('Cron job "'.$job->name.'" diperbarui.', 240),
        ]);

        return back()->with('status', 'Cron job berhasil diperbarui.');
    }

    public function runNow(Request $request, int $cronJob, HostingProvisioner $provisioner): RedirectResponse
    {
        set_time_limit(130);
        $user = $request->user('portal');
        $job = HostingCronJob::query()->where('username', $user->username)->findOrFail($cronJob);

        try {
            $result = $provisioner->request([
                'action' => 'terminal_exec',
                'username' => $user->username,
                'cwd' => $job->working_dir,
                'command' => $job->command,
                'timeout' => 120,
            ]);

            $exitCode = (int) ($result['exit_code'] ?? 1);
            $rawOutput = (string) ($result['output'] ?? '');
            $output = trim((string) preg_replace('/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\\\)|\x1b\[[0-9;?]*[ -\/]*[@-~]/', '', $rawOutput));
            $job->update([
                'last_run_at' => now(),
                'last_status' => $exitCode === 0 ? 'ok' : 'failed',
                'last_output' => Str::limit($output !== '' ? $output : '(tidak ada output)', 4000),
            ]);

            return back()->with(
                'status',
                $exitCode === 0
                    ? 'Cron job "'.$job->name.'" berhasil dijalankan (exit 0).'
                    : 'Cron job "'.$job->name.'" selesai dengan kode error '.$exitCode.'. Cek output terakhir.'
            );
        } catch (Throwable $exception) {
            report($exception);
            $job->update([
                'last_run_at' => now(),
                'last_status' => 'failed',
                'last_output' => Str::limit($exception->getMessage(), 2000),
            ]);

            return back()->withErrors(['cron' => 'Gagal menjalankan cron job: '.$exception->getMessage()]);
        }
    }

    public function destroy(Request $request, int $cronJob, HostingProvisioner $provisioner): RedirectResponse
    {
        $user = $request->user('portal');
        $job = HostingCronJob::query()->where('username', $user->username)->findOrFail($cronJob);
        $backup = $job->only(['username', 'name', 'schedule', 'working_dir', 'command', 'is_active']);
        $jobName = $job->name;
        $job->delete();

        try {
            $this->syncUserCron($user->username, $provisioner);
        } catch (Throwable $exception) {
            HostingCronJob::query()->create($backup);
            report($exception);

            return back()->withErrors(['cron' => 'Cron job gagal dihapus dari sistem: '.$exception->getMessage()]);
        }

        HostingActivity::query()->create([
            'username' => $user->username,
            'aktivitas' => 'cronjob_dihapus',
            'deskripsi' => Str::limit('Cron job "'.$jobName.'" dihapus.', 240),
        ]);

        return back()->with('status', 'Cron job berhasil dihapus.');
    }

    private function validateJob(Request $request): array
    {
        $data = $request->validate([
            'name' => ['required', 'string', 'max:100'],
            'schedule' => ['required', 'string', 'max:64'],
            'working_dir' => ['nullable', 'string', 'max:180', 'regex:/^$|^[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$/'],
            'command' => ['required', 'string', 'max:500'],
            'is_active' => ['sometimes', 'boolean'],
        ]);

        $schedule = preg_replace('/\s+/', ' ', trim($data['schedule']));
        $fields = explode(' ', $schedule);
        if (count($fields) !== 5) {
            throw \Illuminate\Validation\ValidationException::withMessages([
                'schedule' => 'Format jadwal cron harus 5 kolom (menit jam tanggal bulan hari), contoh: */5 * * * *.',
            ]);
        }
        foreach ($fields as $field) {
            if (! preg_match('/^[0-9*,\/-]+$/', $field)) {
                throw \Illuminate\Validation\ValidationException::withMessages([
                    'schedule' => 'Jadwal cron mengandung karakter yang tidak valid.',
                ]);
            }
        }

        $command = trim($data['command']);
        if ($command === '' || preg_match('/[\r\n\0]/', $command)) {
            throw \Illuminate\Validation\ValidationException::withMessages([
                'command' => 'Perintah harus dalam satu baris dan tidak boleh kosong.',
            ]);
        }

        return [
            'name' => trim($data['name']),
            'schedule' => $schedule,
            'working_dir' => trim((string) ($data['working_dir'] ?? ''), '/'),
            'command' => $command,
            'is_active' => array_key_exists('is_active', $data) ? (bool) $data['is_active'] : true,
        ];
    }

    private function syncUserCron(string $username, HostingProvisioner $provisioner): void
    {
        $jobs = HostingCronJob::query()
            ->where('username', $username)
            ->where('is_active', true)
            ->orderBy('id')
            ->get(['id', 'name', 'schedule', 'working_dir', 'command'])
            ->map(fn (HostingCronJob $job) => [
                'id' => (int) $job->id,
                'name' => $job->name,
                'schedule' => $job->schedule,
                'working_dir' => $job->working_dir,
                'command' => $job->command,
            ])
            ->values()
            ->all();

        $provisioner->request([
            'action' => 'sync_cronjobs',
            'username' => $username,
            'jobs' => $jobs,
        ]);
    }

    private function flattenFolders(array $nodes): array
    {
        $result = [];
        foreach ($nodes as $node) {
            $result[] = $node['path'];
            if (! empty($node['children'])) {
                $result = array_merge($result, $this->flattenFolders($node['children']));
            }
        }

        return $result;
    }
}
