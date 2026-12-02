param([switch]$ThermalOnly, [int]$CacheTtlSeconds = 0)
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$cachePath = 'C:\HoracleVPS\thermal_cache.json'
$thermal = $null
if ($CacheTtlSeconds -gt 0 -and (Test-Path $cachePath)) {
    $age = ((Get-Date) - (Get-Item $cachePath).LastWriteTime).TotalSeconds
    if ($age -lt $CacheTtlSeconds) {
        $rawCache = (Get-Content $cachePath -Raw -ErrorAction SilentlyContinue)
        if ($rawCache) {
            if ($ThermalOnly) { Write-Output $rawCache.Trim(); exit 0 }
            try { $thermal = ($rawCache | ConvertFrom-Json)._thermal } catch {}
        }
    }
}

if (-not $thermal) {
    $cpuTemp = $null; $cpuAvg = $null; $coreTemps = @{}; $ssdTemp = $null; $ssdMax = $null; $acpiTemp = $null; $tempSrc = $null
    $dll = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\LibreHardwareMonitor*" -Recurse -Filter "LibreHardwareMonitorLib.dll" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($dll) {
        try {
            [System.Reflection.Assembly]::LoadFrom($dll.FullName) | Out-Null
            $comp = New-Object LibreHardwareMonitor.Hardware.Computer
            $comp.IsCpuEnabled = $true
            $comp.IsStorageEnabled = $true
            $comp.Open()
            foreach ($hw in $comp.Hardware) {
                $hw.Update()
                if ($hw.HardwareType.ToString() -eq 'Cpu') {
                    foreach ($s in $hw.Sensors) {
                        if ($s.SensorType.ToString() -ne 'Temperature' -or $null -eq $s.Value) { continue }
                        $v = [math]::Round([double]$s.Value, 1)
                        if ($s.Name -eq 'CPU Package') { $cpuTemp = $v }
                        elseif ($s.Name -eq 'Core Max' -and $null -eq $cpuTemp) { $cpuTemp = $v }
                        elseif ($s.Name -eq 'Core Average') { $cpuAvg = $v }
                        elseif ($s.Name -match '^CPU Core #\d+$') { $coreTemps[$s.Name] = $v }
                    }
                    if ($null -ne $cpuTemp -or $coreTemps.Count -gt 0) { $tempSrc = 'librehardwaremonitor' }
                } elseif ($hw.HardwareType.ToString() -eq 'Storage') {
                    foreach ($s in $hw.Sensors) {
                        if ($s.SensorType.ToString() -ne 'Temperature' -or $null -eq $s.Value) { continue }
                        if ($s.Name -match 'Composite|Temperature' -and $s.Name -notmatch 'Warning|Critical') {
                            $v = [math]::Round([double]$s.Value, 1)
                            if ($null -eq $ssdTemp -or $v -gt $ssdTemp) { $ssdTemp = $v }
                        } elseif ($s.Name -eq 'Warning Temperature') {
                            $ssdMax = [math]::Round([double]$s.Value, 1)
                        }
                    }
                }
            }
            $comp.Close()
        } catch {}
    }
    if ($null -eq $ssdTemp) {
        try {
            $rel = Get-PhysicalDisk | Get-StorageReliabilityCounter | Where-Object { $_.Temperature -gt 0 } | Select-Object -First 1
            if ($rel) {
                $ssdTemp = [math]::Round([double]$rel.Temperature, 1)
                if ($rel.TemperatureMax -gt 0) { $ssdMax = [math]::Round([double]$rel.TemperatureMax, 1) }
                if (-not $tempSrc) { $tempSrc = 'storage' }
            }
        } catch {}
    }
    try {
        $tz = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature | Select-Object -First 1
        if ($tz -and $tz.CurrentTemperature -gt 2000) {
            $acpiTemp = [math]::Round((([double]$tz.CurrentTemperature) - 2732.0) / 10.0, 1)
        }
    } catch {}

    $thermal = [ordered]@{
        cpu_temp_c = $cpuTemp
        cpu_core_avg_c = $cpuAvg
        core_temps = $coreTemps
        ssd_temp_c = $ssdTemp
        ssd_max_c = $ssdMax
        acpi_temp_c = $acpiTemp
        source = $tempSrc
        sampled_at = [int][double]::Parse((Get-Date -UFormat %s))
    }
    try {
        New-Item -ItemType Directory -Force -Path 'C:\HoracleVPS' | Out-Null
        (@{_thermal = $thermal} | ConvertTo-Json -Compress -Depth 4) | Set-Content -Path $cachePath -Encoding UTF8
    } catch {}
}

if ($ThermalOnly) {
    @{_thermal = $thermal} | ConvertTo-Json -Compress -Depth 4
    exit 0
}

$os = Get-CimInstance Win32_OperatingSystem
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
$disk = Get-PSDrive C
$mt5 = @(Get-Process -Name terminal64 -ErrorAction SilentlyContinue).Count
$kaTask = Get-ScheduledTask -TaskName 'HoracleKeepAwake' -ErrorAction SilentlyContinue
$ka = [bool]($kaTask -and $kaTask.State.ToString() -eq 'Running')

@{
    os = $os.Caption
    cpu_pct = $cpu
    ram_free_mb = [math]::Round($os.FreePhysicalMemory / 1024, 0)
    ram_total_mb = [math]::Round($os.TotalVisibleMemorySize / 1024, 0)
    disk_free_gb = [math]::Round($disk.Free / 1GB, 1)
    mt5_processes = $mt5
    cpu_temp_c = $thermal.cpu_temp_c
    cpu_core_avg_c = $thermal.cpu_core_avg_c
    core_temps = $thermal.core_temps
    ssd_temp_c = $thermal.ssd_temp_c
    ssd_max_c = $thermal.ssd_max_c
    acpi_temp_c = $thermal.acpi_temp_c
    temp_source = $thermal.source
    keep_awake = $ka
} | ConvertTo-Json -Compress -Depth 4
