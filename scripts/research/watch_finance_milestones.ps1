# Run with Windows PowerShell 5.1 in the signed-in user's session.
param(
    [switch]$BoundedAdmission,
    [ValidateRange(1, 3)][int]$BoundedVersion = 1,
    [ValidatePattern('\A[a-z][a-z0-9_]*\z')][string]$OfficialLabel
)

if ($PSBoundParameters.ContainsKey('BoundedVersion') -and -not $BoundedAdmission) {
    throw '-BoundedVersion requires -BoundedAdmission.'
}
if ($OfficialLabel -and (-not $BoundedAdmission -or $BoundedVersion -ne 3)) {
    throw '-OfficialLabel requires bounded admission version 3.'
}

$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$logDir = Join-Path $env:LOCALAPPDATA 'JinRongResearch'
$null = New-Item -ItemType Directory -Force -Path $logDir
$suffix = if (-not $BoundedAdmission) { '' } elseif ($BoundedVersion -eq 1) { '-bounded' } else { "-bounded-v$BoundedVersion" }
if ($OfficialLabel) { $suffix += "-$OfficialLabel" }
$requiredJobs = if ($OfficialLabel) { 1 } else { 2 }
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
import json
import os
from pathlib import Path

root = Path.home() / "wzh/research_evidence/finance_frontier_joint_compact_20261127_v1/serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control"
jobs = {
    "PILOT": root / "joint_timing_tatqa_k4_control_cool300_pilot_v1",
    "OFFICIAL": root / "official_after_verified_pilot_v1",
}
official_label = ""
if official_label:
    jobs = {"OFFICIAL": root.parent / official_label}
prefixes = {}
watch_prefixes = False
if watch_prefixes:
    benchmark = root.parents[2] / "finance_frontier_benchmark_20261120_v2"
    prefixes = {dataset: benchmark / f"joint_full_timing_{dataset}_k4_bounded_thermal_v3"
                for dataset in ("finqa", "tatqa")}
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

for path in jobs.values():
    watch(path.parent)
    watch(path)
reported_prefixes = dict.fromkeys(prefixes, 0)
print("READY")
try:
    while jobs:
        for dataset, path in prefixes.items():
            watch(path.parent)
            watch(path)
            try:
                complete = json.loads((path / "progress.json").read_text())["complete_paired_questions"]
            except FileNotFoundError:
                continue
            if complete > reported_prefixes[dataset]:
                print("PREFIX", dataset, complete, flush=True)
                reported_prefixes[dataset] = complete
        for name, path in list(jobs.items()):
            watch(path)
            receipt = path / "exit.status"
            if receipt.is_file():
                code = receipt.read_text().strip()
                if code.isdecimal():
                    print(name, code, flush=True)
                    del jobs[name]
        if jobs:
            os.read(fd, 16384)
finally:
    os.close(fd)
'@
if ($BoundedAdmission) {
    $remote = $remote.Replace('joint_timing_tatqa_k4_control_cool300_pilot_v1', "joint_timing_tatqa_k4_bounded_thermal_v$BoundedVersion")
    $remote = $remote.Replace('root / "official_after_verified_pilot_v1"', ('root.parent / "official_k4_bounded_thermal_v{0}"' -f $BoundedVersion))
    if ($BoundedVersion -eq 3) { $remote = $remote.Replace('watch_prefixes = False', 'watch_prefixes = True') }
}
if ($OfficialLabel) {
    $remote = $remote.Replace('official_label = ""', ('official_label = "{0}"' -f $OfficialLabel))
}

$shown = [System.Collections.Generic.HashSet[string]]::new()
$prefixesShown = @{ finqa = 0; tatqa = 0 }
if (Test-Path -LiteralPath $log) {
    Get-Content -LiteralPath $log | ForEach-Object {
        if ($_ -match ' (PILOT|OFFICIAL) \d+$') { $null = $shown.Add($Matches[1]) }
        if ($_ -match ' PREFIX (finqa|tatqa) (\d+)$') { $prefixesShown[$Matches[1]] = [int]$Matches[2] }
    }
}

try {
    while ($shown.Count -lt $requiredJobs) {
        $remote | & ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 `
            -o ServerAliveInterval=20 -o ServerAliveCountMax=3 jinrong-dev-campus python3 -u - |
            ForEach-Object {
                if ($_ -eq 'READY') { Write-Receipt 'READY' }
                if ($_ -match '^PREFIX (finqa|tatqa) (\d+)$') {
                    $dataset = $Matches[1]
                    $complete = [int]$Matches[2]
                    if ($complete -gt $prefixesShown[$dataset]) {
                        Write-Receipt "PREFIX $dataset $complete"
                        $prefixesShown[$dataset] = $complete
                    }
                }
                if ($_ -match '^(PILOT|OFFICIAL) (\d+)$' -and $shown.Add($Matches[1])) {
                    $label = if ($Matches[1] -eq 'PILOT') { 'TAT-QA pilot' }
                        elseif ($OfficialLabel) { 'FinQA / TAT-QA reservation' }
                        else { 'FinQA / TAT-QA full benchmark' }
                    $code = $Matches[2]
                    Write-Receipt "$($Matches[1]) $code"
                    $message = if ($code -eq '0') { "GB10: $label completed." } else { "GB10: $label stopped (exit $code)." }
                    try { Show-Milestone $message } catch { Write-Receipt "TOAST_ERROR $($_.Exception.Message)" }
                }
            }
        if ($shown.Count -lt $requiredJobs) {
            Write-Receipt "RECONNECT ssh_exit=$LASTEXITCODE"
            Start-Sleep -Seconds 15
        }
    }
} finally {
    $instance.ReleaseMutex()
    $instance.Dispose()
}
