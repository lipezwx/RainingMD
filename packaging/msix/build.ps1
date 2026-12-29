<#
  Packs the built app (dist\RainingMd) as an MSIX for the Microsoft Store.

    .\packaging\msix\build.ps1            # dist_installer\rainingmd-store-x64.msix
    .\packaging\msix\build.ps1 -Test      # also installs it, starts it and removes it (needs an administrator shell)

  The Store checks that the package carries the identity it gave you. Copy the three values from
  Partner Center > your app > Product identity into these environment variables (on GitHub: Settings >
  Secrets and variables > Actions > Variables, same names):

    MSSTORE_IDENTITY_NAME     Package/Identity/Name
    MSSTORE_PUBLISHER         Package/Identity/Publisher   (CN=...)
    MSSTORE_PUBLISHER_NAME    Package/Properties/PublisherDisplayName

  Without them you get a package that is only good for testing. No certificate is needed: Microsoft
  signs the app when it is published.
#>
param([string]$AppDir = "dist\RainingMd", [string]$OutDir = "dist_installer", [switch]$Test)
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot "..\.."))

function Value($name, $default) { $v = [Environment]::GetEnvironmentVariable($name); if ($v) { $v } else { $default } }
function Run($exe) { & $exe @args | Out-Host; if ($LASTEXITCODE -ne 0) { throw "$exe failed ($LASTEXITCODE)" } }

$identity = Value "MSSTORE_IDENTITY_NAME" "RainingCompany.RainingMd"
$publisher = Value "MSSTORE_PUBLISHER" "CN=RainingCompanyTest"
$version = [regex]::Match((Get-Content rainingmd\__init__.py -Raw), 'APP_VERSION = "([\d.]+)"').Groups[1].Value
if (-not $version) { throw "can't read APP_VERSION" }
if (-not (Test-Path "$AppDir\RainingMd.exe")) { throw "$AppDir\RainingMd.exe not found: run build.bat first" }

$sdk = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
  Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
if (-not $sdk) { throw "Windows SDK not found (winget install Microsoft.WindowsSDK.10.0.26100)" }
$bin = $sdk.DirectoryName

# ---- lay the package out ----
$stage = "build\msix"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item $stage -ItemType Directory -Force | Out-Null
Copy-Item "$AppDir\*" $stage -Recurse
Copy-Item packaging\msix\Assets $stage -Recurse
$xml = Get-Content packaging\msix\AppxManifest.xml -Raw
$values = @{
  IDENTITY_NAME  = $identity
  PUBLISHER      = $publisher
  PUBLISHER_NAME = Value "MSSTORE_PUBLISHER_NAME" "Raining Company"
  DISPLAY_NAME   = Value "MSSTORE_DISPLAY_NAME" "Raining Md"
  VERSION        = "$version.0"    # the Store keeps the fourth number for itself
}
foreach ($k in $values.Keys) { $xml = $xml.Replace("{{$k}}", [Security.SecurityElement]::Escape($values[$k])) }
[IO.File]::WriteAllText((Join-Path (Get-Location) "$stage\AppxManifest.xml"), $xml)

# ---- index the images by size, then pack ----
$config = Join-Path (Get-Location) "build\priconfig.xml"
Run "$bin\makepri.exe" createconfig /cf $config /dq en-US /o
# one index for every size: the default splits them over several packages
[IO.File]::WriteAllText($config, ((Get-Content $config -Raw) -replace '(?s)<packaging>.*?</packaging>', ''))
Run "$bin\makepri.exe" new /pr $stage /cf $config /mn "$stage\AppxManifest.xml" /of "$stage\resources.pri" /o
New-Item $OutDir -ItemType Directory -Force | Out-Null
$msix = "$OutDir\rainingmd-store-x64.msix"
Run "$bin\makeappx.exe" pack /d $stage /p $msix /o
"{0}  {1}  {2:N1} MB" -f $msix, $identity, ((Get-Item $msix).Length / 1MB)

if ($Test) {
  # A throwaway certificate stands in for Microsoft's signature, on a copy of the package.
  $copy = "build\test.msix"
  Copy-Item $msix $copy -Force
  $cert = New-SelfSignedCertificate -Type Custom -Subject $publisher -KeyUsage DigitalSignature -CertStoreLocation Cert:\CurrentUser\My `
    -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
  Export-Certificate -Cert $cert -FilePath build\test.cer | Out-Null
  Import-Certificate -FilePath build\test.cer -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
  Run "$bin\signtool.exe" sign /fd SHA256 /sha1 $cert.Thumbprint $copy
  Add-AppxPackage $copy
  $pkg = Get-AppxPackage -Name $identity
  try {
    Start-Process "shell:AppsFolder\$($pkg.PackageFamilyName)!RainingMd"
    Start-Sleep -Seconds 12
    $app = Get-Process RainingMd -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$($pkg.InstallLocation)\*" }
    if (-not $app) { throw "the installed package did not start, or closed by itself" }
    "Installed as $($pkg.PackageFullName), started and stayed up"
    $app | Stop-Process -Force
  } finally {
    Start-Sleep -Seconds 2
    Remove-AppxPackage $pkg.PackageFullName
    Remove-Item "Cert:\LocalMachine\TrustedPeople\$($cert.Thumbprint)", "Cert:\CurrentUser\My\$($cert.Thumbprint)" -ErrorAction SilentlyContinue
  }
}
