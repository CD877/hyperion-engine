param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{12}$')][string]$TaskId)
$ErrorActionPreference='Stop'
$paths=@(
 [IO.Path]::GetFullPath("C:/Hyperion-Private-Config-$TaskId"),
 [IO.Path]::GetFullPath("X:/Hyperion-Private-Erasure-$TaskId"),
 [IO.Path]::GetFullPath("I:/Hyperion-Private-Erasure-$TaskId")
)
$owned=docker ps -aq --filter "label=io.hyperion.drill.task=$TaskId"
if($LASTEXITCODE -ne 0 -or $owned) { throw 'Owned containers still exist; refusing scratch cleanup' }
$private=docker ps -aq --filter "label=com.docker.compose.project=hyperion-private-$TaskId"
if($LASTEXITCODE -ne 0 -or $private) { throw 'Private project containers still exist; refusing scratch cleanup' }
foreach($path in $paths) {
 if((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Scratch root alias refused' }
 if(-not (Test-Path -LiteralPath $path -PathType Container) -or (Get-Content -LiteralPath (Join-Path $path '.hyperion-owned-task') -Raw) -ne $TaskId) { throw 'Exact scratch ownership mismatch' }
 $resolved=(Resolve-Path -LiteralPath $path).Path
 if([IO.Path]::GetFullPath($resolved) -ne $path) { throw 'Exact scratch path mismatch' }
}
foreach($path in $paths) { Remove-Item -LiteralPath $path -Recurse -Force }
foreach($path in $paths) { if(Test-Path -LiteralPath $path) { throw 'Scratch cleanup incomplete' } }
Write-Output 'exact_scratch_cleanup: PASS'
