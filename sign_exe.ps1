<#
.SYNOPSIS
  Signs ZeroClick.exe with an Authenticode code-signing certificate (SHA-256).

.NOTES
  - Uses a paid/CA certificate if you pass -PfxPath and -PfxPassword.
  - Otherwise creates/reuses a local self-signed code-signing certificate in
    CurrentUser\My for personal testing and exports the public key (.cer) to
    dist\ZeroClick_Publisher.cer.
  - NOTE: A self-signed certificate does NOT automatically remove Windows
    SmartScreen warnings on other PCs. For zero warnings on all PCs worldwide,
    sign with a publicly trusted CA/EV certificate or Microsoft Trusted Signing.
#>
param(
    [string]$ExePath = "$PSScriptRoot\dist\ZeroClick.exe",
    [string]$PfxPath = "",
    [string]$PfxPassword = "",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $ExePath)) {
    throw "Executable not found: $ExePath"
}

$cert = $null
if ($PfxPath -and (Test-Path $PfxPath)) {
    Write-Host "Loading certificate from $PfxPath..."
    $sec = ConvertTo-SecureString -String $PfxPassword -Force -AsPlainText
    $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($PfxPath, $sec)
} else {
    $subject = "CN=Md Nahid Hasan, O=ZeroClick, C=BD"
    $cert = Get-ChildItem -Path Cert:\CurrentUser\My -CodeSigningCert |
        Where-Object { $_.Subject -eq $subject -and $_.NotAfter -gt (Get-Date).AddDays(7) } |
        Select-Object -First 1

    if (-not $cert) {
        Write-Host "Creating self-signed code-signing certificate for $subject..."
        $cert = New-SelfSignedCertificate `
            -Type CodeSigningCert `
            -Subject $subject `
            -FriendlyName "ZeroClick Code Signing (Self-Signed)" `
            -KeyAlgorithm RSA `
            -KeyLength 2048 `
            -HashAlgorithm SHA256 `
            -NotAfter (Get-Date).AddYears(3) `
            -CertStoreLocation "Cert:\CurrentUser\My"
    } else {
        Write-Host "Reusing existing self-signed certificate: $($cert.Thumbprint)"
    }

    $cerOut = Join-Path (Split-Path $ExePath -Parent) "ZeroClick_Publisher.cer"
    Export-Certificate -Cert $cert -FilePath $cerOut -Force | Out-Null
    Write-Host "Exported public certificate: $cerOut"
}

Write-Host "Signing $ExePath..."
try {
    $sig = Set-AuthenticodeSignature -FilePath $ExePath -Certificate $cert -HashAlgorithm SHA256 -TimestampServer $TimestampUrl
} catch {
    Write-Warning "Timestamp server unreachable; signing without timestamp..."
    $sig = Set-AuthenticodeSignature -FilePath $ExePath -Certificate $cert -HashAlgorithm SHA256
}

if ($sig.Status -eq "UnknownError") {
    # Expected when signed with a self-signed cert not yet in Trusted Root
    Write-Host "Signed (self-signed): Status=$($sig.Status), StatusMessage=$($sig.StatusMessage)"
} else {
    Write-Host "Signature Status: $($sig.Status) - $($sig.StatusMessage)"
}

Write-Host "Thumbprint: $($cert.Thumbprint)"
Write-Host "Subject   : $($cert.Subject)"
