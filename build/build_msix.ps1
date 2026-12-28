[CmdletBinding()]
param(
    [string] $IdentityName = $env:MSIX_IDENTITY_NAME,
    [string] $Publisher = $env:MSIX_PUBLISHER,
    [string] $PublisherDisplayName = $env:MSIX_PUBLISHER_DISPLAY_NAME,
    [string] $DisplayName = $env:MSIX_DISPLAY_NAME,
    [string] $Python = "python",
    [string] $SdkBin,
    [switch] $LocalTest
)

$ErrorActionPreference = "Stop"
$options = @()
if ($LocalTest) {
    # Never sign a copy of a production identity for local testing.
    $IdentityName = "DOSSOK.LocalTest"
    $Publisher = "CN=DOSSOK Local Test"
    $PublisherDisplayName = "DOSSOK Local Test"
    $DisplayName = "DOSSOK (Local Test)"
    $options += "--local-test"
}
foreach ($key in "IdentityName", "Publisher", "PublisherDisplayName") {
    if ([string]::IsNullOrWhiteSpace((Get-Variable -Name $key -ValueOnly))) {
        throw "Missing -$key. Use the exact value from Partner Center > Product identity."
    }
}
if (!$DisplayName) { $DisplayName = "DOSSOK" }

if (!$SdkBin) {
    $kits = Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Microsoft\Windows Kits\Installed Roots" -ErrorAction SilentlyContinue
    $defaultRoot = Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Windows Kits\10"
    $roots = @($kits.KitsRoot10, $defaultRoot) | Select-Object -Unique
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "x64" }
    foreach ($root in $roots) {
        if (!$root) { continue }
        $versions = Get-ChildItem -LiteralPath (Join-Path $root "bin") -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^10\.0\.\d+\.\d+$' } |
            Sort-Object { [version]$_.Name } -Descending
        foreach ($version in $versions) {
            $bin = Join-Path $version.FullName $arch
            if ((Test-Path -LiteralPath "$bin\MakeAppx.exe" -PathType Leaf) -and
                (Test-Path -LiteralPath "$bin\MakePri.exe" -PathType Leaf)) {
                $SdkBin = $bin
                break
            }
        }
        if ($SdkBin) { break }
    }
}
if (!$SdkBin -or !(Test-Path -LiteralPath "$SdkBin\MakeAppx.exe" -PathType Leaf) -or
    !(Test-Path -LiteralPath "$SdkBin\MakePri.exe" -PathType Leaf)) {
    throw "MakeAppx.exe and MakePri.exe are required. Install the Windows 10/11 SDK or specify -SdkBin."
}

Write-Host "Windows SDK: $SdkBin"
& $Python -X utf8 (Join-Path $PSScriptRoot "scripts\build_msix.py") `
    "--sdk-bin=$SdkBin" "--identity-name=$IdentityName" "--publisher=$Publisher" `
    "--publisher-display-name=$PublisherDisplayName" "--display-name=$DisplayName" @options
if ($LASTEXITCODE -ne 0) {
    throw "MSIX build failed (exit code $LASTEXITCODE)."
}
