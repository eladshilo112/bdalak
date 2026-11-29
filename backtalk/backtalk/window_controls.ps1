$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new()
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
$data = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$element = [Windows.Automation.AutomationElement]
$scope = [Windows.Automation.TreeScope]::Descendants
$root = $element::FromHandle([IntPtr]([long]$data.hwnd))
if ($root.Current.Name -ne $data.title) { throw "Window identity changed" }
if ($data.op -eq 'visibleText') {
    $condition=[Windows.Automation.PropertyCondition]::new($element::ControlTypeProperty,[Windows.Automation.ControlType]::Text)
    $lines=@($root.FindAll($scope,$condition) | Where-Object {
        -not $_.Current.IsPassword -and -not $_.Current.IsOffscreen -and $_.Current.Name
    } | Select-Object -First 60 | ForEach-Object {$_.Current.Name})
    @{text=($lines -join [Environment]::NewLine)} | ConvertTo-Json -Compress
    exit
}
if ($data.op -in 'choices','select') {
    $candidates=[Windows.Automation.PropertyCondition]::new($element::IsSelectionItemPatternAvailableProperty,$true)
    $items=@($root.FindAll($scope,$candidates) | Where-Object {
        $_.Current.IsEnabled -and -not $_.Current.IsPassword -and -not $_.Current.IsOffscreen -and $_.Current.Name
    })
    if ($data.op -eq 'choices') {
        ConvertTo-Json -Compress -InputObject @($items | ForEach-Object {@{name=$_.Current.Name;rid=($_.GetRuntimeId() -join '.')}})
        exit
    }
    $items=@($items | Where-Object {($_.GetRuntimeId() -join '.') -ceq $data.rid -and $_.Current.Name -ceq $data.name})
    if ($items.Count -ne 1) {throw 'Selection target changed'}
    $pattern=$items[0].GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern)
    $pattern.Select()
    @{selected=$pattern.Current.IsSelected} | ConvertTo-Json -Compress
    exit
}
if ($data.op -in 'fields','write') {
    $condition = [Windows.Automation.PropertyCondition]::new($element::ControlTypeProperty,[Windows.Automation.ControlType]::Edit)
    $fields = @(foreach ($item in $root.FindAll($scope,$condition)) {
        $c = $item.Current
        if ($c.IsPassword -or $c.IsOffscreen -or -not $c.IsEnabled) { continue }
        $pattern = $null
        if ($item.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern,[ref]$pattern) -and -not $pattern.Current.IsReadOnly) {
            [pscustomobject]@{element=$item; pattern=$pattern; name=$c.Name; id=$c.AutomationId; rid=($item.GetRuntimeId() -join '.')}
        }
    })
    if ($data.op -eq 'fields') {
        ConvertTo-Json -Compress -InputObject @($fields | Select-Object name,id,rid)
        exit
    }
    $chosen = @($fields | Where-Object { $_.rid -eq $data.rid -and $_.id -ceq $data.id -and $_.name -ceq $data.name })
    if ($chosen.Count -ne 1) { throw 'Field changed' }
    $p = $chosen[0].pattern
    if ($p.Current.Value -ne '') { @{status='occupied'} | ConvertTo-Json -Compress; exit }
    $p.SetValue([string]$data.text)
    @{status=if ($p.Current.Value -ceq $data.text) {'verified'} else {'unverified'}} | ConvertTo-Json -Compress
    exit
}
if ($data.op -eq 'scroll') {
    $condition = [Windows.Automation.PropertyCondition]::new($element::IsScrollPatternAvailableProperty,$true)
    $areas = @($root.FindAll([Windows.Automation.TreeScope]::Subtree,$condition) | Where-Object {
        -not $_.Current.IsOffscreen -and $_.Current.IsEnabled -and
        $_.GetCurrentPattern([Windows.Automation.ScrollPattern]::Pattern).Current.VerticallyScrollable
    })
    if ($areas.Count -ne 1) { @{status='noUniqueArea'} | ConvertTo-Json -Compress; exit }
    $p = $areas[0].GetCurrentPattern([Windows.Automation.ScrollPattern]::Pattern)
    $before = $p.Current.VerticalScrollPercent
    $amount = if ($data.direction -eq 'down') {'LargeIncrement'} else {'LargeDecrement'}
    $p.Scroll('NoAmount',$amount)
    Start-Sleep -Milliseconds 120
    @{status=if ($before -ne $p.Current.VerticalScrollPercent) {'moved'} else {'unchanged'}} | ConvertTo-Json -Compress
    exit
}
if ($data.op -eq 'display') {
    $cond = [Windows.Automation.PropertyCondition]::new($element::AutomationIdProperty, [string]$data.id)
    $cells = @($root.FindAll($scope,$cond))
    if ($cells.Count -ne 1 -or $cells[0].Current.IsPassword) { throw "No unique accessible display" }
    @{text=$cells[0].Current.Name} | ConvertTo-Json -Compress
    exit
}
$buttons = [Windows.Automation.PropertyCondition]::new($element::ControlTypeProperty,[Windows.Automation.ControlType]::Button)
$items = @($root.FindAll($scope,$buttons) | Where-Object { $_.Current.IsEnabled -and -not $_.Current.IsOffscreen })
if ($data.op -eq 'list') {
    ConvertTo-Json -Compress -InputObject @($items | ForEach-Object { @{name=$_.Current.Name;id=$_.Current.AutomationId} })
    exit
}
if ($data.op -ne 'invoke') {throw "Unknown action"}
$matches = @($items | Where-Object {$_.Current.Name -ceq $data.name -and $_.Current.AutomationId -ceq $data.id})
if ($matches.Count -ne 1) {throw "Button identity changed"}
$pattern = $matches[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern)
$pattern.Invoke()
@{invoked=$true; name=$data.name; window=$data.title} | ConvertTo-Json -Compress

