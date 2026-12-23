param(
    [switch]$SkipSmoke,
    [switch]$InternalReview,
    [switch]$PlotlyPilot,
    # Public candidate: reuse fixed verified PIReader binary
    # No bundled SDK, code signing or DLP settle windows.
    [switch]$Public,
    # Local candidate: preserve the product version without creating a tag.
    [switch]$UnreleasedCandidate,
    [string]$PythonPath,
    [string]$CertificateThumbprint = $env:MINIJMP_SIGNING_THUMBPRINT,
    [ValidateSet('CurrentUser', 'LocalMachine')]
    [string]$CertificateStore = 'CurrentUser',
    [string]$PiSdkDirectory,
    [string]$AfSdkDirectory,
    [string]$SignToolPath
)

# The only release entry point. It never deletes earlier artifacts and never
# changes Defender, DLP or machine policy settings.

$ErrorActionPreference = 'Stop'
$nl = [Environment]::NewLine

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = if ($PythonPath) {
    (Resolve-Path -LiteralPath $PythonPath).Path
} else {
    Join-Path $root '.venv\Scripts\python.exe'
}
$versionInfo = Join-Path $root 'packaging\windows\version_info.txt'
$entry = Join-Path $root 'packaging\windows_web_entrypoint.py'
$makeZip = Join-Path $root 'tools\make_zip.py'
$smoke = Join-Path $root 'tools\smoke_launch.py'
$releaseVersion = 'V2.0'
$productVersion = 'v2.0.0'
if ($Public -and $InternalReview) { throw 'Use either -Public or -InternalReview, not both.' }
if ($PlotlyPilot) { throw 'V2 Windows packages use WebView2 and do not bundle the legacy Tk plot pilot.' }
$isPublicPackage = [bool]($Public -or $UnreleasedCandidate)
if ($UnreleasedCandidate -and ($Public -or $InternalReview)) {
    throw 'Use -UnreleasedCandidate by itself; it already selects the unsigned public package contents.'
}
if ($root.Length -gt 80) {
    throw 'Build path is too long. Place the repository in a local path of at most 80 characters, for example C:\src\MiniJMP.'
}

if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Project Python environment not found: $python"
}
if ($env:OS -ne 'Windows_NT') {
    throw 'Build this Windows package on Windows x64.'
}
if (!$InternalReview) {
if (!$isPublicPackage) {
$CertificateThumbprint = ($CertificateThumbprint -replace '\s', '').ToUpperInvariant()
if ($CertificateThumbprint -notmatch '^[0-9A-F]{40}$') {
    throw 'Provide a code-signing certificate thumbprint with -CertificateThumbprint or MINIJMP_SIGNING_THUMBPRINT.'
}
$certificate = Get-Item -LiteralPath "Cert:\$CertificateStore\My\$CertificateThumbprint" -ErrorAction SilentlyContinue
if (!$certificate -or !$certificate.HasPrivateKey) {
    throw "Code-signing certificate with private key not found in $CertificateStore/My."
}
}
}
if ($isPublicPackage) {
    $readerRecord = Join-Path $root 'packaging/windows/pireader/manifest.json'
    $compiledReader = Join-Path (Split-Path $readerRecord) 'PIReader.exe'
    & $python (Join-Path $root 'tools/verify_public_release.py') --check-reader-input
    if ($LASTEXITCODE -ne 0) { throw 'Fixed PIReader input verification failed.' }
    $readerInput = Get-Content -LiteralPath $readerRecord -Raw | ConvertFrom-Json
} else {
if (!$PiSdkDirectory) { $PiSdkDirectory = Join-Path $root 'PIReader' }
$piSdkNames = @('OSIsoft.PISDK.dll', 'OSIsoft.PISDKCommon.dll', 'OSIsoft.PITimeServer.dll')
if (!$AfSdkDirectory) { $AfSdkDirectory = Join-Path ${env:ProgramFiles(x86)} 'PIPC\AF\PublicAssemblies\4.0' }
$afSdkName = 'OSIsoft.AFSDK.dll'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $csc -PathType Leaf)) {
    throw 'The .NET Framework C# compiler was not found.'
}
$frameworkRelease = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -Name Release -ErrorAction SilentlyContinue).Release
if (!$frameworkRelease -or $frameworkRelease -lt 528040) {
    throw '.NET Framework 4.8 or newer is required to build PIReader.'
}
foreach ($sdkName in $piSdkNames) {
    if (!(Test-Path -LiteralPath (Join-Path $PiSdkDirectory $sdkName) -PathType Leaf)) {
        throw "PI SDK build reference missing: $sdkName in $PiSdkDirectory. Supply legally authorized build references. Do not upload proprietary DLLs without company authorization."
    }
}
if (!(Test-Path -LiteralPath (Join-Path $AfSdkDirectory $afSdkName) -PathType Leaf)) {
    throw "AF SDK build reference missing: $afSdkName in $AfSdkDirectory. Install PI AF Client or supply OSIsoft.AFSDK.dll under its license."
}
$PiSdkDirectory = (Resolve-Path -LiteralPath $PiSdkDirectory).Path
$AfSdkDirectory = (Resolve-Path -LiteralPath $AfSdkDirectory).Path
$piSdkBuildInputs = foreach ($sdkName in $piSdkNames) {
    $sdkPath = Join-Path $PiSdkDirectory $sdkName
    $assemblyVersion = [Reflection.AssemblyName]::GetAssemblyName($sdkPath).Version
    $file = Get-Item -LiteralPath $sdkPath
    $fileVersion = $file.VersionInfo.FileVersion
    $sha256 = (Get-FileHash -LiteralPath $sdkPath -Algorithm SHA256).Hash
    "$sdkName (AssemblyVersion=$assemblyVersion; FileVersion=$fileVersion; SHA256=$sha256)"
}
$afSdkPath = Join-Path $AfSdkDirectory $afSdkName
$afAssemblyVersion = [Reflection.AssemblyName]::GetAssemblyName($afSdkPath).Version
$afFile = Get-Item -LiteralPath $afSdkPath
$afFileVersion = $afFile.VersionInfo.FileVersion
$afSha256 = (Get-FileHash -LiteralPath $afSdkPath -Algorithm SHA256).Hash
$afSdkBuildInput = "$afSdkName (AssemblyVersion=$afAssemblyVersion; FileVersion=$afFileVersion; SHA256=$afSha256)"

}

$envReport = @(& $python (Join-Path $root 'tools\release_env.py') 2>&1)
$envReport | ForEach-Object { Write-Output $_ }
if ($LASTEXITCODE -ne 0) {
    throw 'The build interpreter does not satisfy the release requirements; see the lines above.'
}
$metadata = @(& $python (Join-Path $root 'tools\release_metadata.py') 2>&1)
$metadata | ForEach-Object { Write-Output $_ }
if ($LASTEXITCODE -ne 0) {
    throw 'Version identifiers disagree; fix them before building.'
}

$sourceBundleInfo = Join-Path $root 'SOURCE-BUNDLE-INFO.txt'
if ($Public) {
    # A public candidate must come from the tagged commit itself; it never
    # rebuilds an extracted source ZIP, which carries no Git identity.
    if (Test-Path -LiteralPath $sourceBundleInfo -PathType Leaf) {
        throw 'Public builds need the tagged repository, not an extracted source ZIP.'
    }
    $head = (git -C $root rev-parse HEAD).Trim()
    $branch = "detached HEAD at $productVersion (GitHub Actions)"
    $originMain = (@(git -C $root rev-parse --verify --quiet origin/main) -join '').Trim()
    if (!$originMain) { throw 'Public builds require origin/main to verify the tagged commit.' }
    & git -C $root merge-base --is-ancestor $head $originMain
    if ($LASTEXITCODE -ne 0) { throw 'The tagged commit must already be on origin/main.' }
    $tagCommit = (@(git -C $root rev-parse --verify --quiet "$productVersion^{commit}") -join '').Trim()
    if ($LASTEXITCODE -ne 0 -or $tagCommit -ne $head) {
        throw "The public build must run at HEAD of tag $productVersion; found '$tagCommit' instead of '$head'."
    }

    $dirty = @(git -C $root status --porcelain --untracked-files=normal)
    if ($dirty.Count) {
        throw "Refusing to build from a dirty working tree; commit or remove the $($dirty.Count) changed entries first."
    }
} elseif ($UnreleasedCandidate) {
    if (Test-Path -LiteralPath $sourceBundleInfo -PathType Leaf) {
        throw 'Unreleased candidates must be built from the clean Git checkout.'
    }
    $head = (git -C $root rev-parse HEAD).Trim()
    $branch = (git -C $root branch --show-current).Trim()
    $originMain = (git -C $root rev-parse origin/main).Trim()
    if ($branch -ne 'main') { throw "Candidate builds must run on main; branch is '$branch'." }
    & git -C $root merge-base --is-ancestor origin/main HEAD
    if ($LASTEXITCODE -ne 0) { throw 'origin/main is not an ancestor of HEAD; reconcile the branch before building.' }
    $dirty = @(git -C $root status --porcelain --untracked-files=normal)
    if ($dirty.Count) {
        throw "Refusing to build from a dirty working tree; commit or remove the $($dirty.Count) changed entries first."
    }
} elseif (Test-Path -LiteralPath $sourceBundleInfo -PathType Leaf) {
    $headLine = Get-Content -LiteralPath $sourceBundleInfo |
        Where-Object { $_ -match '^Base Git HEAD: ([0-9a-f]{40})$' } | Select-Object -First 1
    if (!$headLine) { throw 'SOURCE-BUNDLE-INFO.txt has no valid Base Git HEAD.' }
    $head = [regex]::Match($headLine, '^Base Git HEAD: ([0-9a-f]{40})$').Groups[1].Value
    $branch = 'source bundle'
    $originMain = 'not included in source bundle'
    $dirty = @()
    Write-Warning 'Building from the corresponding source ZIP; Git metadata is not included.'
} else {
    $head = (git -C $root rev-parse HEAD).Trim()
    $branch = (git -C $root branch --show-current).Trim()
    $originMain = (git -C $root rev-parse origin/main).Trim()
    if ($branch -ne 'main') { throw "Release builds must run on main; branch is '$branch'." }
    & git -C $root merge-base --is-ancestor origin/main HEAD
    if ($LASTEXITCODE -ne 0) { throw 'origin/main is not an ancestor of HEAD; reconcile the branch before building.' }

    $tagCommit = (git -C $root rev-parse "$productVersion^{}").Trim()
    if ($LASTEXITCODE -ne 0 -or $tagCommit -ne $head) { throw 'The release tag must identify HEAD.' }

    $dirty = @(git -C $root status --porcelain --untracked-files=normal)
    if ($dirty.Count) {
        throw "Refusing to build from a dirty working tree; commit or remove the $($dirty.Count) changed entries first."
    }
}
$artifactVersion = if ($UnreleasedCandidate) { "$releaseVersion-$($head.Substring(0, 7))" } else { $releaseVersion }

$required = @(
    'PIReader\config.example.txt', 'PIReader\tags.example.txt', 'LICENSE',
    'PIReader\PIReader.csproj', 'PIReader\Program.cs', 'PIReader\TimeExpressionParser.cs',
    'PIReader\Properties\AssemblyInfo.cs', 'tools\sign_minijmp_executables.ps1',
    'packaging\windows\PI-SDK-NOTICE.txt',
    'packaging\windows\USAGE.txt', 'packaging\windows\version_info.txt',
    'packaging\windows\splash.png',
    'icon\icon_big.ico', 'code\help.json', 'help', 'user_config\default.conf'
)
foreach ($item in $required) {
    if (!(Test-Path -LiteralPath (Join-Path $root $item))) {
        throw "Required build input is missing: $item"
    }
}
$template = (Get-Content -LiteralPath (Join-Path $root 'PIReader\config.example.txt') -Raw).Replace("`r`n", "`n").Trim()
if ($template -cne "Server=`nUser=`nPassword=`nInterval=5m`nBlockDays=7" -or
    [IO.File]::ReadAllText((Join-Path $root 'PIReader\tags.example.txt')).Trim()) {
    throw 'PIReader templates are not the clean release templates.'
}

$distRoot = Join-Path $root 'dist'
$buildRoot = Join-Path $root "build\windows-pkg-$artifactVersion"
$releaseDir = Join-Path $distRoot "MiniJMP-$artifactVersion"
$auditDir = Join-Path $distRoot "MiniJMP-$artifactVersion-Release"
# Public and internal archives use distinct names.
$archiveName = if ($isPublicPackage) { "MiniJMP-$artifactVersion-Windows-x64-portable.zip" } else { "MiniJMP-$artifactVersion-Windows-x64.zip" }
$releaseZip = Join-Path $auditDir $archiveName
$sourceZip = Join-Path $auditDir "MiniJMP-$artifactVersion-Source.zip"
$hashFile = if ($isPublicPackage) {
    Join-Path $auditDir "SHA256SUMS-$artifactVersion.txt"
} else {
    Join-Path $distRoot "MiniJMP-$artifactVersion-SHA256SUMS.txt"
}
$recordDir = if ($isPublicPackage) { Join-Path $buildRoot 'records' } else { Join-Path $root 'docs\release' }
$buildLog = Join-Path $recordDir "pyinstaller-build-$artifactVersion.txt"
$manifestPath = Join-Path $recordDir "build-inputs-$artifactVersion.txt"

# Never overwrite or remove earlier artifacts.
$existing = @($auditDir, $releaseDir, $releaseZip, $sourceZip, $hashFile, $buildLog, $manifestPath,
    $buildRoot) | Where-Object { Test-Path -LiteralPath $_ }
if ($existing) {
    throw ('Existing release output is preserved; review it before moving it aside for a separate build:' + $nl + ($existing -join $nl))
}
New-Item -ItemType Directory -Path $distRoot, $auditDir, $recordDir, $buildRoot -Force | Out-Null
$rawDist = Join-Path $buildRoot 'dist'
$workPath = Join-Path $buildRoot 'work'
$specPath = Join-Path $buildRoot 'spec'
New-Item -ItemType Directory -Path $rawDist, $workPath, $specPath -Force | Out-Null

$pyinstallerArgs = @(
    '--noconfirm', '--clean', '--onedir', '--windowed', '--noupx',
    '--contents-directory', '_internal', '--name', 'MiniJMP',
    '--icon', (Join-Path $root 'icon\icon_big.ico'),
    '--version-file', $versionInfo,
    '--specpath', $specPath, '--workpath', $workPath, '--distpath', $rawDist,
    '--paths', (Join-Path $root 'code'),
    '--hidden-import', 'openpyxl', '--hidden-import', 'xlrd', '--hidden-import', 'pyarrow.parquet',
    # appdirs uses its ctypes path lookup without optional Python COM automation.
    '--exclude-module', 'win32com', '--exclude-module', 'pythoncom',
    '--add-data', ((Join-Path $root 'code\help.json') + ':.' ),
    '--add-data', ((Join-Path $root 'help') + ':help'),
    '--add-data', ((Join-Path $root 'user_config\default.conf') + ':user_config'),
    '--add-data', ((Join-Path $root 'sample_data\coatings.csv') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\Gasket.xlsx') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\ctrl_chart_test.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\CPK_sample.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\GRR_crossed.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\fit_sample_data.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\gasket.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\car_poll.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\correlation.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\Nested_GRR.dexpl') + ':sample_data'),
    '--add-data', ((Join-Path $root 'sample_data\dists.dexpl') + ':sample_data'),
    $entry
)
# The V2 desktop is the same WebView2 runtime in public, unsigned candidate,
# internal review and signed builds. Environment checks cover the locked Web deps.
$webDir = Join-Path $root 'web-ui'
& npm --prefix $webDir ci
if ($LASTEXITCODE -ne 0) { throw 'Installing the locked Web frontend dependencies failed.' }
$webOutput = Join-Path $buildRoot 'frontend'
& npm --prefix $webDir run build -- --outDir $webOutput
if ($LASTEXITCODE -ne 0) { throw 'Compiling the Web frontend failed.' }
$page = Join-Path $webOutput 'index.html'
$license = Join-Path $webOutput '.vite\license.md'
$webModule = Join-Path $buildRoot 'minijmp_web_assets.py'
& $python -c "import sys; from pathlib import Path; source, dest = map(Path, sys.argv[1:]); html = source.read_text(encoding='utf-8'); assert len(html.encode('utf-8')) < 2**21; dest.write_text('HTML = ' + repr(html), encoding='utf-8')" $page $webModule
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $license)) { throw 'Web frontend asset or license check failed.' }
# Reuse the V1.x image, losslessly converted for Win32's native bitmap loader.
# PyInstaller's --splash would reintroduce Tcl/Tk into V2.
$splashBitmap = Join-Path $buildRoot 'splash.bmp'
& $python -c "import sys; from PIL import Image; Image.open(sys.argv[1]).save(sys.argv[2], format='BMP')" (Join-Path $root 'packaging\windows\splash.png') $splashBitmap
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $splashBitmap)) { throw 'Converting the Windows startup image failed.' }
$pyinstallerArgs = @('--paths', $root, '--paths', $buildRoot,
    '--add-data', ($splashBitmap + ':.'),
    '--exclude-module', 'webview.platforms.cef', '--exclude-module', 'webview.platforms.qt',
    '--exclude-module', 'webview.platforms.gtk', '--exclude-module', 'webview.platforms.cocoa',
    '--exclude-module', 'tkinter', '--exclude-module', '_tkinter',
    '--exclude-module', 'stat_table_view',
    '--exclude-module', 'matplotlib.backends.backend_tkagg', '--exclude-module', 'matplotlib.backends._backend_tk',
    '--exclude-module', 'pandastable_local', '--exclude-module', 'pandastable') + $pyinstallerArgs
$pyinstallerArgs = @('--exclude-module', 'plotly', '--exclude-module', 'tkwry') + $pyinstallerArgs

$envReport | Set-Content -LiteralPath $buildLog -Encoding utf8
if (!$isPublicPackage) {
Write-Output 'Building PIReader from project source...'
$piBuild = Join-Path $buildRoot 'pireader'
New-Item -ItemType Directory -Path $piBuild | Out-Null
$compiledReader = Join-Path $piBuild 'PIReader.exe'
$readerSources = @('TimeExpressionParser.cs', 'Program.cs', 'Properties\AssemblyInfo.cs') |
    ForEach-Object { Join-Path $root ('PIReader\' + $_) }
$readerReferences = @("/reference:$afSdkPath")
foreach ($sdkName in $piSdkNames) {
    $readerReferences += "/reference:$(Join-Path $PiSdkDirectory $sdkName)"
}
$readerArgs = @('/nologo', '/platform:x86', '/optimize+') + $readerReferences +
    @('/reference:System.Web.Extensions.dll', "/out:$compiledReader") + $readerSources
& $csc @readerArgs *>> $buildLog
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $compiledReader -PathType Leaf)) {
    throw "Compiling PIReader from source failed; see $buildLog"
}
}
"Building MiniJMP $productVersion with PyInstaller" | Add-Content -LiteralPath $buildLog
# PyInstaller writes ordinary progress to stderr; only its exit code decides.
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $python -m PyInstaller @pyinstallerArgs *>> $buildLog
    $buildExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($buildExit -ne 0) {
    throw "PyInstaller failed with exit code $buildExit. See $buildLog"
}
if ($branch -ne 'source bundle' -and ((git -C $root rev-parse HEAD).Trim() -ne $head -or
        @(git -C $root status --porcelain --untracked-files=normal).Count)) {
    throw 'The source checkout changed during PyInstaller. Rebuild from the original clean checkout.'
}
Get-Content -LiteralPath $buildLog -Tail 5 | ForEach-Object { Write-Output $_ }

$rawApp = Join-Path $rawDist 'MiniJMP'
if (!(Test-Path -LiteralPath (Join-Path $rawApp 'MiniJMP.exe') -PathType Leaf) -or
    !(Test-Path -LiteralPath (Join-Path $rawApp '_internal') -PathType Container)) {
    throw 'PyInstaller did not produce MiniJMP.exe and _internal.'
}
if (!$isPublicPackage) {
    $readerInfo = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($compiledReader)
    $assemblyInfo = Get-Content -LiteralPath (Join-Path $root 'PIReader/Properties/AssemblyInfo.cs') -Raw
    $readerVersion = [regex]::Match($assemblyInfo, 'AssemblyFileVersion\("([^"]+)"\)').Groups[1].Value
    if (!$readerVersion -or $readerInfo.ProductName -ne 'MiniJMP PI Reader' -or $readerInfo.FileVersion -ne $readerVersion) {
        throw 'PIReader product name or file version does not match its source metadata.'
    }
}
$externalIcons = Get-ChildItem -LiteralPath $rawApp -File -Recurse -Filter 'icon.png'
if ($externalIcons) {
    throw ('Unexpected external runtime icon.png found: ' + (($externalIcons.FullName) -join ', '))
}
# pyarrow ships C++ headers, import libraries and the Flight/Substrait/Dataset
# binaries that MiniJMP never loads; keep Parquet, tables, compute and filesystem.
& $python (Join-Path $root 'tools\prune_pyinstaller_bundle.py') (Join-Path $rawApp '_internal\pyarrow') *>> $buildLog
if ($LASTEXITCODE -ne 0) { throw 'Pruning unused pyarrow components failed.' }

Copy-Item -LiteralPath $rawApp -Destination $releaseDir -Recurse
Copy-Item -LiteralPath (Join-Path $root 'LICENSE') -Destination (Join-Path $releaseDir 'LICENSE')
$usageText = (Get-Content -LiteralPath (Join-Path $root 'packaging\windows\USAGE.txt') -Raw -Encoding utf8).TrimEnd()
if ($isPublicPackage) {
    $usageText += $nl + $nl + '本公开候选包包含自研 PIReader.exe，不提供 OSIsoft/AVEVA SDK DLL。PIReader 默认优先使用 AF SDK，失败自动回退 PI SDK；config.txt 设置 Sdk=PI 可强制 PI SDK，导入界面可切换取数引擎。使用 PI 需要目标电脑合法安装兼容的 PI AF Client（AF SDK）或 PI SDK/PIPC。默认配置为 PIReader/config.txt。PIReader 版本和摘要见 BUILD-INFO.txt。'
}
Copy-Item -LiteralPath $license -Destination (Join-Path $releaseDir 'WEB-THIRD-PARTY-LICENSES.md')
Copy-Item -LiteralPath (Join-Path $webDir 'node_modules\echarts\NOTICE') -Destination (Join-Path $releaseDir 'ECHARTS-NOTICE.txt')
Set-Content -LiteralPath (Join-Path $releaseDir 'README.txt') -Value $usageText -Encoding utf8

Copy-Item -LiteralPath (Join-Path $root 'packaging\windows\PI-SDK-NOTICE.txt') -Destination (Join-Path $releaseDir 'PI-SDK-NOTICE.txt')

# PIReader sits beside the EXE: frozen modules live in _internal, so the app
# root resolves to the EXE directory. Local config and tags files never ship.
$piTarget = Join-Path $releaseDir 'PIReader'
$piSource = Join-Path $root 'PIReader'
New-Item -ItemType Directory -Path $piTarget -Force | Out-Null
Copy-Item -LiteralPath $compiledReader -Destination (Join-Path $piTarget 'PIReader.exe')
Copy-Item -LiteralPath (Join-Path $piSource 'config.example.txt') -Destination (Join-Path $piTarget 'config.txt')
Copy-Item -LiteralPath (Join-Path $piSource 'tags.example.txt') -Destination (Join-Path $piTarget 'tags.txt')
if (!$isPublicPackage) {
foreach ($sdkName in $piSdkNames) {
    $sdkInput = Join-Path $PiSdkDirectory $sdkName
    $sdkOutput = Join-Path $piTarget $sdkName
    Copy-Item -LiteralPath $sdkInput -Destination $sdkOutput
    if ((Get-FileHash -LiteralPath $sdkInput -Algorithm SHA256).Hash -ne
        (Get-FileHash -LiteralPath $sdkOutput -Algorithm SHA256).Hash) {
        throw "PI SDK copy hash mismatch: $sdkName"
    }
}
$sdkComponents = @(foreach ($sdkName in $piSdkNames) {
    $sdkPath = Join-Path $piTarget $sdkName
    [pscustomobject][ordered]@{
        File = $sdkName
        AssemblyVersion = [Reflection.AssemblyName]::GetAssemblyName($sdkPath).Version.ToString()
        FileVersion = (Get-Item -LiteralPath $sdkPath).VersionInfo.FileVersion
        SHA256 = (Get-FileHash -LiteralPath $sdkPath -Algorithm SHA256).Hash
        SourceCategory = 'Supplied proprietary OSIsoft/AVEVA PI SDK; compilation reference and bundled runtime component'
    }
})
$sdkComponents | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $releaseDir 'SDK-COMPONENTS.json') -Encoding utf8
}
$buildMode = if ($UnreleasedCandidate) {
    'Unreleased Public candidate (unsigned, no PI SDK)'
} elseif ($Public) {
    'Public tagged build (unsigned, no PI SDK)'
} elseif ($InternalReview) { 'InternalReview (not approved for deployment)' } else { 'Formal trusted signature' }
if ($UnreleasedCandidate) {
    $signatureInfo = @('未签名：本地候选包不进行代码签名，也不作为正式发布。')
} elseif ($Public) {
    $signatureInfo = @('未签名：公开构建不使用企业代码签名证书；下载后请核对发布方和 SHA256SUMS。')
} elseif ($InternalReview) {
    $signatureInfo = @('代码签名状态：暂未实施，企业审批及替代控制说明由申请人另行提供。')
    foreach ($exe in @((Join-Path $releaseDir 'MiniJMP.exe'), (Join-Path $piTarget 'PIReader.exe'))) {
        if ((Get-AuthenticodeSignature -FilePath $exe).Status -ne 'NotSigned') {
            throw "Internal review expects an unsigned source-built executable: $exe"
        }
    }
} else {
$signArgs = @{
    Thumbprint = $CertificateThumbprint
    StoreLocation = $CertificateStore
    MiniJMPExe = (Join-Path $releaseDir 'MiniJMP.exe')
    PIReaderExe = (Join-Path $piTarget 'PIReader.exe')
}
if ($SignToolPath) { $signArgs.SignTool = $SignToolPath }
$signatureInfo = @(& (Join-Path $root 'tools\sign_minijmp_executables.ps1') @signArgs)
$signatureInfo | ForEach-Object { Write-Output $_ }
if ($signatureInfo.Count -ne 2 -or @($signatureInfo | Where-Object {
    !$_.Trusted -or !$_.IntegrityVerified -or $_.Status -ne 'Valid'
}).Count) {
    throw 'Formal release requires valid, trusted Authenticode signatures on both executables.'
}
}
$noticeMode = @('--web-desktop')
if ($isPublicPackage) { $noticeMode += '--public' }
& $python (Join-Path $root 'tools\write_third_party_notices.py') $releaseDir @noticeMode
if ($LASTEXITCODE -ne 0) { throw 'Generating third-party notices failed.' }

$os = Get-CimInstance Win32_OperatingSystem
$pythonVersion = (@(& $python -c "import sys; print('.'.join(map(str, sys.version_info[:3])))") -join '').Trim()
$pyinstallerVersion = (@(& $python -m PyInstaller --version) -join '').Trim()
$coreVersions = & $python -c "import importlib.metadata as m; names=['numpy','scipy','pandas','pyarrow','matplotlib','seaborn','statsmodels','openpyxl','xlrd','Pillow','prettytable']; print('; '.join(n+' '+m.version(n) for n in names))"
$treeState = if ($branch -eq 'source bundle') {
    'Built from the corresponding source ZIP; Git metadata is not included, so changes after extraction are not measured.'
} elseif ($dirty.Count) {
    "$($dirty.Count) uncommitted or untracked entries were present; the build used the files on disk, not a clean checkout."
} else {
    'Working tree was clean; build inputs matched Git HEAD.'
}
$piBundlingNote = if ($isPublicPackage) {
    'Public candidate: PIReader/PIReader.exe reused from the fixed verified input; no OSIsoft/AVEVA SDK DLLs bundled. PIReader prefers AF SDK by default and falls back to PI SDK; Sdk=PI in config.txt forces PI SDK, and the import dialog can switch engines. Default config: PIReader/config.txt. Target machine requires a legally installed compatible PI AF Client (AF SDK) or PI SDK/PIPC; see BUILD-INFO.txt for the PIReader version and digest.'
} else {
    'MiniJMP 内部 Windows 包随附三个 PI SDK 相关组件，用于支持 AF SDK 失败回退和强制 PI SDK 数据访问。PIReader 默认优先使用 AF SDK，失败自动回退 PI SDK；config.txt 设置 Sdk=PI 可强制 PI SDK，导入界面可切换取数引擎。AF SDK 由目标机安装的 PI AF Client 提供，不随包分发。PI 数据导入功能须在已取得相应授权、安装并正确配置 PI AF Client（AF SDK）或 PI SDK/PIPC 运行环境，且具有 PI Server 访问权限的企业办公终端上使用。随包组件不构成完整的 PI System 运行环境，也不代表授予额外的软件使用或再分发许可。'
}
$buildInfoLines = @(
    "MiniJMP $productVersion Windows x64",
    "Release name: $artifactVersion",
    "Build mode: $buildMode",
    $piBundlingNote,
    "Base Git HEAD: $head",
    "Git Tag: $(if ($UnreleasedCandidate) { 'none (unreleased candidate)' } elseif ($branch -eq 'source bundle') { 'unverified (source bundle)' } else { $productVersion })",
    "Build time: $([DateTimeOffset]::Now.ToString('o'))",
    "Branch: $branch",
    "Origin/main: $originMain",
    "Working tree: $treeState",
    "Python: $pythonVersion",
    "PyInstaller: $pyinstallerVersion (onedir, windowed, noupx, _internal, icon, native Win32 splash)",
    "Windows: $($os.Caption), version $($os.Version), build $($os.BuildNumber), $($os.OSArchitecture)",
    "Core dependencies: $coreVersions"
)
if (!$isPublicPackage) {
    $buildInfoLines += @(
        ("PI SDK build references and bundled proprietary runtime files: " + ($piSdkBuildInputs -join '; ')),
        ("AF SDK build reference (default runtime, PI SDK fallback): " + $afSdkBuildInput),
        'PIReader: built from project source for .NET Framework 4.8, x86; prefers AF SDK by default and falls back to PI SDK, while Sdk=PI forces PI SDK; three proprietary OSIsoft PI SDK DLLs are distributed in PIReader/ for fallback or forced PI SDK mode.',
        'AF SDK is not bundled: the target machine must have a compatible PI AF Client (AF SDK) installed for the default path. The bundled DLLs do not include or register the full PI SDK/PIPC runtime. Target-machine runtime, licensing and PI Server connectivity were not verified.'
    )
} else {
    $buildInfoLines += @(
        'PIReader: reused verified binary',
        "PIReader version: $($readerInput.version)"
    )
    if ($readerInput.source_commit) {
        $buildInfoLines += "PIReader source commit: $($readerInput.source_commit)"
    }
    if ($readerInput.field_validation) {
        $buildInfoLines += "PIReader field validation: $($readerInput.field_validation)"
    }
    if ($readerInput.source_sha256) {
        foreach ($sourceHash in $readerInput.source_sha256.PSObject.Properties) {
            $buildInfoLines += "PIReader source SHA256 $($sourceHash.Name): $($sourceHash.Value)"
        }
    }
}
$buildInfoLines += "PIReader SHA256: $((Get-FileHash -LiteralPath (Join-Path $piTarget 'PIReader.exe') -Algorithm SHA256).Hash)"
if (!$isPublicPackage) {
    foreach ($sourceName in @('PIReader.csproj', 'Program.cs', 'TimeExpressionParser.cs', 'Properties/AssemblyInfo.cs')) {
        $buildInfoLines += "PIReader source SHA256 ${sourceName}: $((Get-FileHash -LiteralPath (Join-Path $piSource $sourceName) -Algorithm SHA256).Hash)"
    }
}
$buildInfoLines += @(
    ("Authenticode: " + ($signatureInfo -join '; ')),
    'Defender, TsdEncrypt/DLP and non-admin execution on office machines were not verified by this build.'
)
$buildInfoLines += @(
    'Desktop runtime: WebView2 (offline embedded frontend; Microsoft Edge WebView2 Runtime required)',
    "Frontend SHA256: $((Get-FileHash -LiteralPath $page -Algorithm SHA256).Hash)"
)
$buildInfo = $buildInfoLines -join $nl
Set-Content -LiteralPath (Join-Path $releaseDir 'BUILD-INFO.txt') -Value $buildInfo -Encoding utf8
@(
    "Corresponding source archive: MiniJMP-$artifactVersion-Source.zip",
    "Base Git HEAD: $head",
    'Repository: https://github.com/summeredge/Minijmp',
    'The source ZIP contains the corresponding source files and build scripts; it omits .git, OSIsoft/AVEVA PI SDK/AF SDK assemblies and real PI connection settings.',
    'WebView2 build prerequisites and the separate PIReader inputs are listed in PACKAGING.md and SOURCE-BUNDLE-INFO.txt.'
) -join $nl | Set-Content -LiteralPath (Join-Path $releaseDir 'SOURCE-CODE.txt') -Encoding utf8

if ($isPublicPackage) {
    foreach ($name in @('BUILD-INFO.txt', 'SOURCE-CODE.txt')) {
        Copy-Item -LiteralPath (Join-Path $releaseDir $name) -Destination (Join-Path $auditDir $name)
    }
}
$sbomArgs = @($releaseDir, $auditDir, (Join-Path $workPath 'MiniJMP'), '--commit', $head, '--web-desktop')
if ($UnreleasedCandidate) { $sbomArgs += @('--tag', 'unreleased') }
elseif ($branch -eq 'source bundle') { $sbomArgs += @('--tag', 'source-bundle') }
& $python (Join-Path $root 'tools\write_release_sbom.py') @sbomArgs
if ($LASTEXITCODE -ne 0) { throw 'SBOM generation failed.' }

# Stage the sources actually used from disk, in TEMP so DLP-synced folders
# cannot rewrite them mid-archive.
foreach ($file in Get-ChildItem -LiteralPath $releaseDir -File -Recurse) {
    if ($file.FullName.Substring($releaseDir.Length).Length + 80 -gt 240) {
        throw "Runtime entry exceeds the supported installation path budget: $($file.FullName)"
    }
}
$sourceStage = Join-Path $env:TEMP ('MiniJMP-source-' + [guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path $sourceStage -Force | Out-Null
    $staged = & $python $makeZip 'stage-source' $root $sourceStage '--web-desktop'
    if ($LASTEXITCODE -ne 0) { throw 'Staging corresponding sources failed.' }
    Write-Output $staged

    $sourceInfo = @(
        "MiniJMP $productVersion corresponding source",
        "Release name: $artifactVersion",
    "Build mode: $buildMode",
    $piBundlingNote,
        "Base Git HEAD: $head",
        "Release branch: $branch",
        "Working tree: $treeState",
        'This archive contains the MiniJMP and PIReader project sources. The public PIReader binary input and any recorded provenance are described in packaging/windows/pireader/manifest.json.',
        'SOURCE-MANIFEST.txt lists every staged file except the manifest itself, with its SHA256 at packaging time.',
        'The source ZIP omits .git and OSIsoft/AVEVA PI SDK/AF SDK assemblies; a compatible PI AF Client (AF SDK, default) or PI SDK/PIPC (fallback/forced PI) and .NET Framework 4.8 build tools must be supplied under their applicable licenses to rebuild PIReader.',
        'Repository origin: https://github.com/summeredge/Minijmp'
    ) -join $nl
    Set-Content -LiteralPath (Join-Path $sourceStage 'SOURCE-BUNDLE-INFO.txt') -Value $sourceInfo -Encoding utf8
    & $python (Join-Path $root 'tools\write_third_party_notices.py') $sourceStage @noticeMode
    if ($LASTEXITCODE -ne 0) { throw 'Generating source bundle third-party notices failed.' }

    & $python $makeZip 'scan' $sourceStage
    if ($LASTEXITCODE -ne 0) { throw 'Encrypted (DLP) files found in the staged sources.' }

    & $python $makeZip 'manifest' $sourceStage (Join-Path $sourceStage 'SOURCE-MANIFEST.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Writing the source manifest failed.' }
    & $python $makeZip 'manifest' $releaseDir $manifestPath
    if ($LASTEXITCODE -ne 0) { throw 'Writing the runtime manifest failed.' }

    & $python $makeZip 'make' $releaseDir $releaseZip
    if ($LASTEXITCODE -ne 0) { throw 'Creating the runtime archive failed.' }
    & $python $makeZip 'make' $sourceStage $sourceZip '--root-name' "MiniJMP-$artifactVersion-source"
    if ($LASTEXITCODE -ne 0) { throw 'Creating the source archive failed.' }
} finally {
    if (Test-Path -LiteralPath $sourceStage) {
        Remove-Item -LiteralPath $sourceStage -Recurse -Force
    }
}

& $python $makeZip 'scan' $releaseDir
if ($LASTEXITCODE -ne 0) { throw 'Encrypted (DLP) files found in the package.' }

# Transparent encryption can rewrite archives after they land, and it changes
# size without touching mtime. Only the local internal build waits for that; a
# hosted runner reads the finished archive back immediately.
if (!$isPublicPackage) {
    Write-Output 'Waiting 120s for the transparent-encryption rewrite to settle...'
    1..4 | ForEach-Object { Start-Sleep -Seconds 30 }
}
$settleInterval = if ($isPublicPackage) { '0' } else { '15' }
$settleAttempts = if ($isPublicPackage) { '1' } else { '3' }
$artifacts = @($releaseZip, $sourceZip)
$digests = @{}
foreach ($artifact in $artifacts) {
    $line = @(& $python $makeZip 'rehash' $artifact '--interval' $settleInterval '--attempts' $settleAttempts)
    if ($LASTEXITCODE -ne 0) { throw "Hashing $artifact failed: $line" }
    $digests[$artifact] = ($line -join '').Trim() -replace '^SHA256=', ''
}

$exeRelative = "MiniJMP-$artifactVersion/MiniJMP.exe"
$inspect = @(& $python $makeZip 'inspect' $releaseZip '--entry' $exeRelative)
if ($LASTEXITCODE -ne 0) { throw "Runtime archive failed CRC or entry checks: $inspect" }
$inspect | ForEach-Object { Write-Output $_ }
$zipExeHash = @($inspect | Where-Object { $_ -like 'ENTRY-SHA256=*' })[0] -replace '^ENTRY-SHA256=', ''
$exeLine = @(& $python $makeZip 'rehash' (Join-Path $releaseDir 'MiniJMP.exe') '--interval' $settleInterval '--attempts' $settleAttempts)
if ($LASTEXITCODE -ne 0) { throw "Hashing MiniJMP.exe failed: $exeLine" }
$exeHash = ($exeLine -join '').Trim() -replace '^SHA256=', ''
if ($zipExeHash -ne $exeHash) {
    throw "The EXE inside the archive differs from the built EXE ($zipExeHash vs $exeHash)."
}
$hashLines = @()
if ($isPublicPackage) {
    # A candidate only publishes files that live beside SHA256SUMS, so every
    # listed digest can be re-checked after download. The CSV inventories stay
    # out: a transparent-encryption client rewrites .csv after it is written.
    $hashLines += "$($digests[$releaseZip])  $archiveName"
    $hashLines += "$($digests[$sourceZip])  MiniJMP-$artifactVersion-Source.zip"
    foreach ($name in @('SBOM.cdx.json', 'BUILD-INFO.txt', 'SOURCE-CODE.txt')) {
        $path = Join-Path $auditDir $name
        $hashLines += "$((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash)  $name"
    }
} else {
    $hashLines += "$exeHash  $exeRelative"
    $piRelative = "MiniJMP-$artifactVersion/PIReader/PIReader.exe"
    $piInspect = @(& $python $makeZip 'inspect' $releaseZip '--entry' $piRelative)
    if ($LASTEXITCODE -ne 0) { throw "PIReader archive entry failed CRC or entry checks: $piInspect" }
    $zipPiHash = @($piInspect | Where-Object { $_ -like 'ENTRY-SHA256=*' })[0] -replace '^ENTRY-SHA256=', ''
    $piLine = @(& $python $makeZip 'rehash' (Join-Path $piTarget 'PIReader.exe') '--interval' $settleInterval '--attempts' $settleAttempts)
    if ($LASTEXITCODE -ne 0) { throw "Hashing PIReader.exe failed: $piLine" }
    $piHash = ($piLine -join '').Trim() -replace '^SHA256=', ''
    if ($zipPiHash -ne $piHash) {
        throw "The PIReader inside the archive differs from the built EXE ($zipPiHash vs $piHash)."
    }
    $hashLines += "$piHash  $piRelative"
    $hashLines += "$($digests[$releaseZip])  $archiveName"
    $hashLines += "$($digests[$sourceZip])  MiniJMP-$artifactVersion-Source.zip"
}
$hashes = $hashLines -join $nl
Set-Content -LiteralPath $hashFile -Value $hashes -Encoding ascii

if (!$isPublicPackage) {
    Write-Output 'Re-verifying after SHA256SUMS was written (90s window)...'
    1..3 | ForEach-Object { Start-Sleep -Seconds 30 }
}
foreach ($artifact in $artifacts) {
    $line = @(& $python $makeZip 'rehash' $artifact '--interval' $settleInterval '--attempts' $settleAttempts)
    if ($LASTEXITCODE -ne 0) { throw "Hashing $artifact failed on re-verification: $line" }
    $current = ($line -join '').Trim() -replace '^SHA256=', ''
    if ($current -ne $digests[$artifact]) {
        throw "Bytes drifted after packaging; recorded $($digests[$artifact]) but read $current. Do not distribute this build."
    }
}
& $python $makeZip 'scan' $hashFile
if ($LASTEXITCODE -ne 0) { throw 'SHA256SUMS was replaced by a DLP container; rewrite it before distributing.' }

if (!$SkipSmoke) {
    $smokeArgs = @('--ready-title', 'MiniJMP · 工作区')
    & $python $smoke (Join-Path $releaseDir 'MiniJMP.exe') 90 @smokeArgs
    if ($LASTEXITCODE -ne 0) { throw 'Smoke launch of the dist build failed.' }
    $unzipRoot = Join-Path $env:TEMP ('MJ-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
    try {
        & $python -m zipfile -e $releaseZip $unzipRoot
        if ($LASTEXITCODE -ne 0) { throw 'Extracting the runtime archive failed.' }
        & $python $smoke (Join-Path $unzipRoot "MiniJMP-$artifactVersion\MiniJMP.exe") 90 @smokeArgs
        if ($LASTEXITCODE -ne 0) { throw 'Smoke launch of the unzipped build failed.' }
    } finally {
        if (Test-Path -LiteralPath $unzipRoot) { Remove-Item -LiteralPath $unzipRoot -Recurse -Force }
    }
}

$published = @($releaseZip, $sourceZip, (Join-Path $releaseDir 'MiniJMP.exe'))
$published += (Join-Path $piTarget 'PIReader.exe')
Get-Item -LiteralPath $published | Select-Object FullName, Length
Get-Content -LiteralPath $hashFile
Write-Output "Build log: $buildLog"
Write-Output "Runtime manifest: $manifestPath"

if (!$isPublicPackage -and $branch -ne 'source bundle') {
    & $python (Join-Path $root 'tools\release_metadata.py') '--finalize' $releaseDir $auditDir
    if ($LASTEXITCODE -ne 0) { throw 'Review package finalization failed.' }
}

if ($isPublicPackage) {
    $verifyArgs = @($auditDir, '--release', $artifactVersion, '--commit', $head)
    if ($UnreleasedCandidate) { $verifyArgs += '--unreleased-candidate' }
    & $python (Join-Path $root 'tools\verify_public_release.py') @verifyArgs
    if ($LASTEXITCODE -ne 0) { throw 'Public candidate verification failed; do not distribute this build.' }
}
