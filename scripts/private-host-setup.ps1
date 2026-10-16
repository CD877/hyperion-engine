# Explicit NEW-root preparation. Never called by private-up.
param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{12}$')][string]$TaskId)
$ErrorActionPreference='Stop'
$paths=@(
  "C:/Hyperion-Private-Config-$TaskId",
  "X:/Hyperion-Private-Erasure-$TaskId",
  "I:/Hyperion-Private-Erasure-$TaskId"
)
$absolute=@($paths | ForEach-Object { [IO.Path]::GetFullPath($_) })
if ($absolute[0] -ne [IO.Path]::GetFullPath("C:/Hyperion-Private-Config-$TaskId") -or
    $absolute[1] -ne [IO.Path]::GetFullPath("X:/Hyperion-Private-Erasure-$TaskId") -or
    $absolute[2] -ne [IO.Path]::GetFullPath("I:/Hyperion-Private-Erasure-$TaskId")) { throw 'Root scope mismatch' }
foreach($path in $absolute) { if(Test-Path -LiteralPath $path) { throw 'Refusing existing root or history' } }
$topology=@(Get-Partition -DriveLetter X,I | Select-Object DriveLetter,DiskNumber,PartitionNumber)
if($topology.Count -ne 2 -or $topology[0].DiskNumber -eq $topology[1].DiskNumber) { throw 'Independent physical journal disks required' }
$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User
$system=[System.Security.Principal.SecurityIdentifier]::new('S-1-5-18')
foreach($path in $absolute) {
  New-Item -ItemType Directory -Path $path | Out-Null
  $acl=New-Object System.Security.AccessControl.DirectorySecurity
  $acl.SetOwner($sid)
  $acl.SetAccessRuleProtection($true,$false)
  foreach($principal in @($sid,$system)) {
    $rule=[System.Security.AccessControl.FileSystemAccessRule]::new($principal,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
    $acl.AddAccessRule($rule)
  }
  Set-Acl -LiteralPath $path -AclObject $acl
  $actual=Get-Acl -LiteralPath $path
  if(-not $actual.AreAccessRulesProtected -or $actual.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) { throw 'Private root ACL failed' }
  foreach($rule in $actual.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier])) {
    if($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Value -notin @($sid.Value,$system.Value)) { throw 'Unexpected root access' }
  }
  [IO.File]::WriteAllText((Join-Path $path '.hyperion-owned-task'),$TaskId)
}
@{task_id=$TaskId;config_root=$absolute[0];primary=$absolute[1];recovery=$absolute[2];topology=$topology;acl='protected-current-user-and-SYSTEM-only'} | ConvertTo-Json -Depth 4
