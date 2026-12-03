# Run with Windows PowerShell 5.1 in the signed-in user's session.
param(
    [switch]$BoundedAdmission,
    [ValidateRange(1, 3)][int]$BoundedVersion = 1
)

if ($PSBoundParameters.ContainsKey('BoundedVersion') -and -not $BoundedAdmission) {
    throw '-BoundedVersion requires -BoundedAdmission.'
}

$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$logDir = Join-Path $env:LOCALAPPDATA 'JinRongResearch'
$null = New-Item -ItemType Directory -Force -Path $logDir
$suffix = if (-not $BoundedAdmission) { '' } elseif ($BoundedVersion -eq 1) { '-bounded' } else { "-bounded-v$BoundedVersion" }
$log = Join-Path $logDir "finance-milestones$suffix.log"
$instance = [System.Threading.Mutex]::new($false, "Local\JinRongFinanceMilestones$suffix")
if (-not $instance.WaitOne(0)) { $instance.Dispose(); exit 0 }

function Write-Receipt([string]$Value) {
    Add-Content -LiteralPath $log -Encoding UTF8 -Value "$([DateTimeOffset]::Now.ToString('o')) $Value"
}

function Show-Milestone([string]$Message) {
    $manager = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
    $toastType = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]
    $document = $manager::GetTemplateContent(0)
    $document.GetElementsByTagName('text').Item(0).AppendChild($document.CreateTextNode($Message)) | Out-Null
    $notifier = $manager::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\PowerShell_ISE.exe')
    $notifier.Show($toastType::new($document))
}

$remote = @'
import ctypes
import os
from pathlib import Path

root = Path.home() / "wzh/research_evidence/finance_frontier_joint_compact_20261127_v1/serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control"
jobs = {
    "PILOT": root / "joint_timing_tatqa_k4_control_cool300_pilot_v1",
    "OFFICIAL": root / "official_after_verified_pilot_v1",
}
watch_source_pair = False
if watch_source_pair:
    jobs["SOURCE"] = jobs["OFFICIAL"]
    jobs["GREEDY"] = jobs["OFFICIAL"]
    jobs["OVERLAP"] = jobs["OFFICIAL"]
lib = ctypes.CDLL(None, use_errno=True)
fd = lib.inotify_init1(os.O_CLOEXEC)
if fd < 0:
    raise OSError(ctypes.get_errno(), "inotify_init1")
watched = set()

def watch(path):
    if path not in watched and path.is_dir():
        if lib.inotify_add_watch(fd, os.fsencode(path), 0x00000008 | 0x00000080 | 0x00000100) < 0:
            raise OSError(ctypes.get_errno(), str(path))
        watched.add(path)

def read_status(name, path):
    if name == "SOURCE":
        training = path / "source_window.exit.status"
        if training.is_file():
            code = training.read_text().strip()
            if code.isdecimal() and code != "0":
                return code
        receipt = path / "source_comparison.exit.status"
    elif name == "GREEDY":
        run = path / "control_greedy_train240_v1.exit.status"
        if run.is_file():
            code = run.read_text().strip()
            if code.isdecimal() and code != "0":
                return code
        receipt = path / "greedy_gate_comparison.exit.status"
    elif name == "OVERLAP":
        run = path / "joint_timing_tatqa_k4_cloud_overlap_trial_v1.exit.status"
        if run.is_file():
            code = run.read_text().strip()
            if code.isdecimal() and code != "0":
                return code
        receipt = path / "cloud_overlap_trial.exit.status"
    else:
        receipt = path / "exit.status"
    code = receipt.read_text().strip() if receipt.is_file() else ""
    return code if code.isdecimal() else None

for path in jobs.values():
    watch(path.parent)
    watch(path)
print("READY")
try:
    while "PILOT" in jobs or "OFFICIAL" in jobs:
        for name, path in list(jobs.items()):
            watch(path)
            code = read_status(name, path)
            if code is not None:
                print(name, code, flush=True)
                del jobs[name]
        if "PILOT" in jobs or "OFFICIAL" in jobs:
            os.read(fd, 16384)
finally:
    os.close(fd)
'@
if ($BoundedAdmission) {
    $remote = $remote.Replace('joint_timing_tatqa_k4_control_cool300_pilot_v1', "joint_timing_tatqa_k4_bounded_thermal_v$BoundedVersion")
    $remote = $remote.Replace('root / "official_after_verified_pilot_v1"', ('root.parent / "official_k4_bounded_thermal_v{0}"' -f $BoundedVersion))
    if ($BoundedVersion -eq 3) {
        $remote = $remote.Replace('watch_source_pair = False', 'watch_source_pair = True')
    }
}

$shown = [System.Collections.Generic.HashSet[string]]::new()
if (Test-Path -LiteralPath $log) {
    Get-Content -LiteralPath $log | ForEach-Object {
        if ($_ -match ' (PILOT|SOURCE|GREEDY|OVERLAP|OFFICIAL) \d+$') { $null = $shown.Add($Matches[1]) }
    }
}

try {
    while (-not ($shown.Contains('PILOT') -and $shown.Contains('OFFICIAL'))) {
        $remote | & ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 `
            -o ServerAliveInterval=20 -o ServerAliveCountMax=3 jinrong-dev-campus python3 -u - |
            ForEach-Object {
                if ($_ -eq 'READY') { Write-Receipt 'READY' }
                if ($_ -match '^(PILOT|SOURCE|GREEDY|OVERLAP|OFFICIAL) (\d+)$' -and $shown.Add($Matches[1])) {
                    $label = switch ($Matches[1]) {
                        'PILOT' { 'TAT-QA pilot' }
                        'SOURCE' { 'Matched training comparison' }
                        'GREEDY' { 'Single-answer gate comparison' }
                        'OVERLAP' { 'Cloud work during GPU cooldown trial' }
                        'OFFICIAL' { 'FinQA / TAT-QA full benchmark' }
                    }
                    $code = $Matches[2]
                    Write-Receipt "$($Matches[1]) $code"
                    $message = if ($code -eq '0') { "GB10: $label completed." } else { "GB10: $label stopped (exit $code)." }
                    try { Show-Milestone $message } catch { Write-Receipt "TOAST_ERROR $($_.Exception.Message)" }
                }
            }
        if (-not ($shown.Contains('PILOT') -and $shown.Contains('OFFICIAL'))) {
            Write-Receipt "RECONNECT ssh_exit=$LASTEXITCODE"
            Start-Sleep -Seconds 15
        }
    }
} finally {
    $instance.ReleaseMutex()
    $instance.Dispose()
}
