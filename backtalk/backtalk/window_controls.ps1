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

