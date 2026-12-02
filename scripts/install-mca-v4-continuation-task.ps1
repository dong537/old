# Render or install one disabled MCA V4 continuation task. Never enable/start it.
param(
    [Parameter(Mandatory = $true)][string]$PythonExe,
    [switch]$RenderXml,
    [switch]$Check,
    [switch]$Install
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

if (@($RenderXml, $Check, $Install | Where-Object { [bool]$_ }).Count -ne 1) {
    throw 'Specify exactly one of -RenderXml, -Check, or -Install.'
}
if (-not [System.IO.Path]::IsPathRooted($PythonExe)) {
    throw 'PythonExe must be an absolute path.'
}
$PythonExe = [System.IO.Path]::GetFullPath($PythonExe)
if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw 'PythonExe not found.'
}

$ProjectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$Wrapper = Join-Path $PSScriptRoot 'run-mca-v4-continuation-scheduled.py'
$Controller = Join-Path $PSScriptRoot 'run-mca-interleave-v4-continuation.py'
$History = Join-Path $PSScriptRoot 'verify-mca-v4-continuation-history.py'
$TaskName = 'Eldercare-MCA-Interleave-V4-Continuation-20261120'
$TaskPath = '\'
foreach ($path in @($Wrapper, $Controller, $History)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required script absent: $path"
    }
}

# These are the reviewed A/B bytes before cycle 1. A changed dependency must
# be examined separately; the live controller also pins its implementation SHA.
$Frozen = @{
    'run-mca-interleave-v4-continuation.py' = 'D2EF612407DFD4AE6E795246E72A337FA074F79BA0BA2CDA749D07B09D2405CA'
    'collect-mca-v4-continuation-locked.py' = 'F045139F3B6922427DAB8BFAAA58A3C69CFE33373A0BB7B627BCB3E4804EF987'
    'attest-mca-v4-grey-handoff.py' = '675867D82414EE28562AA46C01515AD92E5EC7282D34D7C6066B6B296C9A3E43'
}
foreach ($entry in $Frozen.GetEnumerator()) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $entry.Key) -Algorithm SHA256).Hash
    if ($actual -ne $entry.Value) {
        throw "Reviewed V4 script bytes changed: $($entry.Key)"
    }
}

function Escape-XmlText([string]$value) {
    return [System.Security.SecurityElement]::Escape($value)
}

function Test-TaskContract($Task, [string]$ExpectedPython,
                           [string]$ExpectedRoot, [string]$ExpectedArguments) {
    return ([string]$Task.State -eq 'Disabled' -and
        [string]$Task.Settings.MultipleInstances -eq 'IgnoreNew' -and
        @($Task.Actions).Count -eq 1 -and
        @($Task.Triggers).Count -eq 1 -and
        [string]$Task.Triggers[0].Repetition.Interval -eq 'PT1H' -and
        $Task.Actions[0].Execute -eq $ExpectedPython -and
        $Task.Actions[0].WorkingDirectory -eq $ExpectedRoot -and
        $Task.Actions[0].Arguments -eq $ExpectedArguments)
}

$StartBoundary = (Get-Date).AddHours(1).ToString('s')
$UserSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$Arguments = '"' + $Wrapper + '" --run --max-areas 10 --max-ids 5'
$Xml = @"
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>One bounded MCA V4 continuation cycle; disabled until manual review.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <Repetition><Interval>PT1H</Interval><Duration>P1D</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <StartBoundary>$StartBoundary</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$(Escape-XmlText $UserSid)</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <Enabled>false</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$(Escape-XmlText $PythonExe)</Command>
      <Arguments>$(Escape-XmlText $Arguments)</Arguments>
      <WorkingDirectory>$(Escape-XmlText $ProjectRoot)</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@

if ($RenderXml) {
    [Console]::Write($Xml)
    exit 0
}

$OldTaskNames = @(
    'Eldercare-MCA-FirstPages-Handoff',
    'Eldercare-MCA-Interleave-V2-20261119',
    'Eldercare-MCA-Interleave-V3-20261119',
    'Eldercare-MCA-Observed-Stage-Handoff-20261119',
    'Eldercare-MCA-Roots-20261119',
    'Eldercare-MCA-Stage-Handoff-20261119',
    'Eldercare-MCA-Tree-20261119',
    'Eldercare-MCA-Tree-Auto-20261119'
)
foreach ($name in $OldTaskNames) {
    $old = Get-ScheduledTask -TaskPath $TaskPath -TaskName $name -ErrorAction Stop
    if ([string]$old.State -ne 'Disabled') {
        throw "Old MCA task is not Disabled: $name"
    }
}

# Pure local checks; --preflight cannot contact the official website.
Push-Location -LiteralPath $ProjectRoot
try {
    $PreflightOutput = & $PythonExe $Wrapper --preflight --max-areas 10 --max-ids 5
    $PreflightExit = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($PreflightExit -ne 0) {
    throw 'V4 scheduler wrapper preflight failed.'
}
$Preflight = ($PreflightOutput | Out-String | ConvertFrom-Json)
if ($Preflight.phase -notin @('eligible', 'waiting_capacity') -or $Preflight.requestsSent -ne 0) {
    throw 'V4 scheduler wrapper did not produce a no-request admission.'
}

$Existing = Get-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -ne $Existing) {
    if ($Install) {
        throw 'Task already exists; installation never overwrites it.'
    }
    if (-not (Test-TaskContract $Existing $PythonExe $ProjectRoot $Arguments)) {
        throw 'Existing V4 task action, trigger or settings differ from reviewed contract.'
    }
    [pscustomobject]@{phase='already_installed_disabled'; taskName=$TaskName; preflight=$Preflight.phase} |
        ConvertTo-Json -Compress
    exit 0
}
if ($Check) {
    [pscustomobject]@{phase='ready_to_install'; taskName=$TaskName; preflight=$Preflight.phase} |
        ConvertTo-Json -Compress
    exit 0
}

Register-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -Xml $Xml -ErrorAction Stop | Out-Null
$Created = Get-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction Stop
if (-not (Test-TaskContract $Created $PythonExe $ProjectRoot $Arguments)) {
    Disable-ScheduledTask -InputObject $Created -ErrorAction Stop | Out-Null
    throw 'Registered task contract differs; task was disabled.'
}
[pscustomobject]@{phase='installed_disabled'; taskName=$TaskName; preflight=$Preflight.phase} |
    ConvertTo-Json -Compress
