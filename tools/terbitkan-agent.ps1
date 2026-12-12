<#
  Terbitkan versi agent: tanda tangani agent\logrok-agent.ps1, simpan ke rilis\agent.json, dan buat agent-logrok.zip.
  Jalankan lewat terbitkan-agent.bat di folder LOG-ROK. Setelah itu atur pengirimannya di dashboard, halaman Agent.

  Saat pertama kali dijalankan, skrip membuat kunci penerbit (file .pfx berpassword).
  Kunci atau password hilang = semua PC harus dipasang manual lagi. Simpan salinannya di flashdisk.
#>
param(
    [string]$App = (Split-Path -Parent $PSScriptRoot),
    [string]$Key = '',                    # bawaan: folder "kunci" di sebelah folder LOG-ROK
    [Security.SecureString]$Password      # bawaan: ditanyakan
)
$ErrorActionPreference = 'Stop'
if (-not $Key) { $Key = Join-Path (Split-Path -Parent $App) 'kunci\penerbit.pfx' }
$agentDir = Join-Path $App 'agent'
$script = Join-Path $agentDir 'logrok-agent.ps1'
$pubFile = Join-Path $agentDir 'penerbit.xml'
$relFile = Join-Path $App 'rilis\agent.json'
$sha = [Security.Cryptography.HashAlgorithmName]::SHA256
$pad = [Security.Cryptography.RSASignaturePadding]::Pkcs1
$ext = [Security.Cryptography.X509Certificates.RSACertificateExtensions]

function Stop-Publish([string]$msg) { Write-Host "GAGAL: $msg" -ForegroundColor Red; exit 1 }
function ConvertTo-Plain([Security.SecureString]$s) { (New-Object Net.NetworkCredential('', $s)).Password }
function Write-File([string]$path, [string]$text) {
    [void](New-Item -ItemType Directory -Path (Split-Path -Parent $path) -Force)
    [IO.File]::WriteAllText("$path.baru", $text, (New-Object Text.UTF8Encoding $false))
    Move-Item "$path.baru" $path -Force
}

try {
    # 1. Periksa agent
    $bytes = [IO.File]::ReadAllBytes($script)
    if (@($bytes | Where-Object { $_ -gt 127 }).Count) { Stop-Publish 'logrok-agent.ps1 berisi huruf non-ASCII, bisa rusak di PowerShell 5.1.' }
    $bad = $null
    [void][Management.Automation.Language.Parser]::ParseFile($script, [ref]$null, [ref]$bad)
    if ($bad) { Stop-Publish "logrok-agent.ps1 salah tulis: $($bad[0].Message)" }
    $m = [regex]::Match([Text.Encoding]::ASCII.GetString($bytes), "(?m)^\`$AgentVersion = '(\d+\.\d+(?:\.\d+)?)'")
    if (-not $m.Success) { Stop-Publish 'nomor versi ($AgentVersion) tidak terbaca.' }
    $version = $m.Groups[1].Value
    $b64 = [Convert]::ToBase64String($bytes)
    if (Test-Path $relFile) {
        $old = Get-Content $relFile -Raw | ConvertFrom-Json
        if ([version]$old.version -gt [version]$version) { Stop-Publish "versi $version lebih lama dari rilis sekarang ($($old.version))." }
        if ($old.version -eq $version -and $old.script -ne $b64) { Stop-Publish "isi agent berubah tetapi versinya masih $version. Naikkan `$AgentVersion dulu." }
    }
    Write-Host "Agent versi $version"

    # 2. Kunci penerbit
    if (-not (Test-Path $Key)) {
        if (Test-Path $pubFile) { Stop-Publish "kunci penerbit tidak ada di $Key. Kembalikan dari salinan flashdisk. Jangan membuat kunci baru: PC yang sudah terpasang akan menolaknya." }
        Write-Host ''
        Write-Host 'Pertama kali: membuat kunci penerbit. Buat password baru, minimal 12 huruf, dan simpan baik-baik.' -ForegroundColor Cyan
        if (-not $Password) {
            $Password = Read-Host 'Password kunci penerbit' -AsSecureString
            if ((ConvertTo-Plain $Password) -cne (ConvertTo-Plain (Read-Host 'Ulangi password' -AsSecureString))) { Stop-Publish 'password tidak sama.' }
        }
        if ($Password.Length -lt 12) { Stop-Publish 'password minimal 12 huruf.' }
        $prm = New-Object Security.Cryptography.CngKeyCreationParameters
        $prm.ExportPolicy = 'AllowPlaintextExport'   # perlu supaya bisa disimpan ke file .pfx berpassword
        $prm.Parameters.Add((New-Object Security.Cryptography.CngProperty('Length', [BitConverter]::GetBytes(3072), 'None')))
        # NullString: kunci hanya di memori. $null biasa menjadi nama kosong dan kuncinya tersimpan di Windows.
        $rsaNew = New-Object Security.Cryptography.RSACng([Security.Cryptography.CngKey]::Create([Security.Cryptography.CngAlgorithm]::Rsa, [NullString]::Value, $prm))
        $req = New-Object Security.Cryptography.X509Certificates.CertificateRequest('CN=LOG-ROK Penerbit Agent', $rsaNew, $sha, $pad)
        $crt = $req.CreateSelfSigned([DateTimeOffset]::UtcNow.AddDays(-1), [DateTimeOffset]::UtcNow.AddYears(30))
        $dir = Split-Path -Parent $Key
        if (-not (Test-Path $dir)) {
            [void](New-Item -ItemType Directory -Path $dir)
            & icacls.exe $dir /inheritance:r /grant:r "*$([Security.Principal.WindowsIdentity]::GetCurrent().User.Value):(OI)(CI)F" '*S-1-5-32-544:(OI)(CI)F' /Q | Out-Null
            if ($LASTEXITCODE -ne 0) { Stop-Publish "tidak bisa mengatur izin folder $dir" }
        }
        [IO.File]::WriteAllBytes($Key, $crt.Export('Pfx', $Password))
        $made = $true
    } elseif (-not $Password) { $Password = Read-Host 'Password kunci penerbit' -AsSecureString }
    try { $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2([IO.File]::ReadAllBytes($Key), $Password, 'EphemeralKeySet') }
    catch { Stop-Publish 'password salah atau file kunci rusak.' }
    $pub = $ext::GetRSAPublicKey($cert).ToXmlString($false)
    if ((Test-Path $pubFile) -and [IO.File]::ReadAllText($pubFile).Trim() -ne $pub) { Stop-Publish 'kunci ini bukan pasangan penerbit.xml yang terpasang di PC.' }

    # 3. Tanda tangani, lalu periksa dengan cara yang sama seperti agent
    $sig = $ext::GetRSAPrivateKey($cert).SignData($bytes, $sha, $pad)
    $chk = [Security.Cryptography.RSA]::Create()
    $chk.FromXmlString($pub)
    if (-not $chk.VerifyData($bytes, $sig, $sha, $pad)) { Stop-Publish 'tanda tangan tidak cocok.' }
    if (-not (Test-Path $pubFile)) { Write-File $pubFile $pub }
    Write-File $relFile ([ordered]@{ version = $version; published = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ', [Globalization.CultureInfo]::InvariantCulture)
        script = $b64; signature = [Convert]::ToBase64String($sig) } | ConvertTo-Json)

    # 4. Paket pemasangan manual untuk PC baru
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $zip = Join-Path $App 'agent-logrok.zip'
    if (Test-Path "$zip.baru") { Remove-Item "$zip.baru" -Force }
    $z = [IO.Compression.ZipFile]::Open("$zip.baru", 'Create')
    try {
        foreach ($f in 'install-agent.bat', 'install-agent.ps1', 'logrok-agent.ps1', 'uninstall-agent.ps1', 'penerbit.xml') {
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, (Join-Path $agentDir $f), "agent/$f")
        }
    } finally { $z.Dispose() }
    Move-Item "$zip.baru" $zip -Force
    if ((Get-Content (Join-Path $agentDir 'install-agent.bat') -Raw) -match 'ganti-token-ini') { Write-Host 'PERINGATAN: install-agent.bat belum diisi alamat server dan token.' -ForegroundColor Yellow }

    Write-Host ''
    Write-Host "SELESAI. Agent $version diterbitkan." -ForegroundColor Green
    Write-Host '  PC yang sudah bisa update otomatis : atur di dashboard, halaman Agent.'
    Write-Host "  PC baru / agent di bawah 1.4        : pasang manual dari $zip"
    if ($made) {
        Write-Host ''
        Write-Host "PENTING: salin $Key ke flashdisk dan simpan di tempat aman." -ForegroundColor Yellow
        Write-Host 'Kalau file atau password itu hilang, semua PC harus dipasang manual lagi.' -ForegroundColor Yellow
    }
} catch { Stop-Publish $_.Exception.Message }
