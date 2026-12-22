<#
  probe_wmi_schema.ps1 - READ-ONLY. Prints the metadata (qualifiers) WMI holds about the
  HP BIOS interface, so we can see how hpqBIOSInt0 differs from hpqBIOSInt4.
  It only reads class definitions; it never calls a BIOS method.

  Run in a normal or admin PowerShell:
    powershell -ExecutionPolicy Bypass -File .\probe_wmi_schema.ps1
#>
$ns = 'root\wmi'

function Format-Quals($quals) {
    if (-not $quals) { return '(none)' }
    ($quals | ForEach-Object { '{0}={1}' -f $_.Name, ($_.Value -join ',') }) -join '; '
}

$cls = Get-CimClass -Namespace $ns -ClassName hpqBIntM
"=== hpqBIntM (class) ==="
Format-Quals $cls.CimClassQualifiers
""

foreach ($name in 'hpqBIOSInt0', 'hpqBIOSInt4') {
    $m = $cls.CimClassMethods | Where-Object Name -eq $name
    "=== method $name ==="
    "qualifiers: " + (Format-Quals $m.Qualifiers)
    foreach ($p in $m.Parameters) {
        "  param $($p.Name) [$($p.CimType)]: " + (Format-Quals $p.Qualifiers)
    }
    ""
}

foreach ($c in 'hpqBDataIn', 'hpqBDataOut0', 'hpqBDataOut4') {
    $k = Get-CimClass -Namespace $ns -ClassName $c
    "=== class $c ==="
    "class qualifiers: " + (Format-Quals $k.CimClassQualifiers)
    foreach ($p in $k.CimClassProperties) {
        "  $($p.Name) [$($p.CimType)]: " + (Format-Quals $p.Qualifiers)
    }
    ""
}